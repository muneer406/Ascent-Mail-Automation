import os
import time
import signal
import sys
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import pickle

from app.rag import RAG
from app.email_reader import get_service, read_emails, mark_as_read
from app.email_sender import send_email, send_escalation_email
from app.processor import process_email
from app.config import SCOPES, validate_config
from app.db import EmailDatabase
from app.logger_config import logger


class MailAutomationSystem:
    def __init__(self):
        self.rag = None
        self.service = None
        self.db = EmailDatabase()
        self.error_count = 0
        self.max_errors = 5
        self.shutdown_requested = False

    def shutdown(self):
        """Graceful shutdown with cleanup"""
        logger.info("Initiating graceful shutdown...")

        self.shutdown_requested = True

        # Close database connections
        try:
            # The database class handles connection cleanup automatically
            # but we can add any additional cleanup here
            logger.info("Database connections cleaned up")
        except Exception as e:
            logger.error(f"Error during database cleanup: {e}")

        # Close Gmail service (if needed)
        try:
            if self.service:
                # Gmail API doesn't require explicit cleanup
                logger.info("Gmail service cleanup completed")
        except Exception as e:
            logger.error(f"Error during service cleanup: {e}")

        # Final statistics
        try:
            escalated = self.db.get_escalated_threads()
            logger.info(
                f"Shutdown complete. {len(escalated)} escalated tickets pending review.")
        except Exception as e:
            logger.error(f"Error getting final statistics: {e}")

        logger.info("Graceful shutdown completed.")

    def authenticate(self):
        """Authenticate with Gmail API"""
        try:
            creds = None

            if os.path.exists('token.pickle'):
                with open('token.pickle', 'rb') as token:
                    creds = pickle.load(token)
                logger.info("Loaded cached credentials")

            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    logger.info("Refreshing expired credentials")
                    creds.refresh(Request())
                else:
                    logger.info("Starting new authentication flow")
                    flow = InstalledAppFlow.from_client_secrets_file(
                        'credentials/credentials.json', SCOPES)
                    creds = flow.run_local_server(port=0)

                with open('token.pickle', 'wb') as token:
                    pickle.dump(creds, token)
                    logger.info("Credentials saved")

            self.service = get_service(creds)
            logger.info("Gmail API authenticated successfully")
            return True

        except Exception as e:
            logger.error(f"Authentication failed: {e}", exc_info=True)
            return False

    def load_faq(self):
        """Load FAQ data into RAG system"""
        try:
            if not os.path.exists('data/faq.txt'):
                logger.error("FAQ file not found at data/faq.txt")
                return False

            self.rag = RAG("data/faq.txt")
            logger.info("FAQ loaded successfully")
            return True

        except Exception as e:
            logger.error(f"Error loading FAQ: {e}", exc_info=True)
            return False

    def process_single_email(self, email):
        """Process a single email and send response"""
        try:
            # Process email with escalation logic
            result = process_email(self.rag, email, self.db)

            action = result["action"]
            reason = result["reason"]
            response = result.get("response")

            logger.info(f"Processing result: {action} - {reason}")

            # Send response based on action
            if action == "auto_replied":
                send_email(
                    self.service,
                    to=email["sender"],
                    subject=email["subject"],
                    message_text=response,
                    thread_id=email.get("thread_id"),
                    in_reply_to=email.get("message_id")
                )
                logger.info(f"Auto-reply sent to {email['sender']}")

                # Mark email as read only for auto-replied emails
                mark_as_read(self.service, email["id"])

            elif action == "escalated":
                # Send reassuring response to applicant
                try:
                    send_email(
                        self.service,
                        to=email["sender"],
                        subject=email["subject"],
                        message_text=response,
                        thread_id=email.get("thread_id"),
                        in_reply_to=email.get("message_id")
                    )
                    logger.info(
                        f"Applicant response sent to {email['sender']}")
                except Exception as e:
                    logger.error(f"Failed to send applicant response: {e}")
                    # Continue with escalation even if applicant response fails

                # Send escalation notice to team
                escalation_success = send_escalation_email(
                    self.service,
                    to=email["sender"],
                    subject=email["subject"],
                    query=email["body"],
                    reason=reason
                )

                if escalation_success:
                    logger.warning(f"Escalation sent for: {email['subject']}")
                else:
                    logger.critical(
                        f"CRITICAL: Escalation failed for: {email['subject']} - Manual intervention required")
                    # Still mark as escalated in DB even if email failed
                    # The critical logs above will alert administrators

                # Do NOT mark escalated emails as read - leave them unread for manual review

            elif action == "error":
                logger.error(f"Error processing email: {reason}")
                self.error_count += 1
                if self.error_count >= self.max_errors:
                    logger.critical(
                        f"Reached max error count ({self.max_errors}). Stopping.")
                    return False
                return True

            # Reset error count on success
            self.error_count = 0

            return True

        except Exception as e:
            logger.error(f"Error in process_single_email: {e}", exc_info=True)
            self.error_count += 1
            return self.error_count < self.max_errors

    def run_loop(self, check_interval: int = 60):
        """Main event loop with configuration validation and graceful shutdown"""
        logger.info("=" * 60)
        logger.info("Starting Ascent Mail Automation System")
        logger.info("=" * 60)

        # Validate configuration before proceeding
        try:
            logger.info("Validating configuration...")
            validate_config()
            logger.info("Configuration validation successful")
        except ValueError as e:
            logger.critical(f"Configuration validation failed: {e}")
            return

        # Authenticate and load FAQ
        if not self.authenticate():
            logger.critical("Failed to authenticate with Gmail")
            return

        if not self.load_faq():
            logger.critical("Failed to load FAQ data")
            return

        logger.info(
            f"System ready. Checking for emails every {check_interval} seconds")
        logger.info("Press Ctrl+C to stop")

        iteration = 0
        consecutive_errors = 0
        max_consecutive_errors = self.max_errors

        try:
            while True:
                # Check for shutdown request
                if self.shutdown_requested:
                    logger.info("Shutdown requested, exiting main loop...")
                    break

                iteration += 1
                try:
                    logger.info(
                        f"\n--- Check #{iteration} at {time.strftime('%Y-%m-%d %H:%M:%S')} ---")

                    # Read unread emails
                    emails = read_emails(self.service, unread_only=True)

                    if not emails:
                        logger.info("No unread emails found")
                    else:
                        logger.info(f"Found {len(emails)} unread email(s)")

                        for i, email in enumerate(emails, 1):
                            # Check for shutdown during email processing
                            if self.shutdown_requested:
                                logger.info(
                                    "Shutdown requested during email processing, stopping...")
                                break

                            logger.info(
                                f"\nProcessing email {i}/{len(emails)}")

                            # Check if email already processed
                            if self.db.email_exists(email["id"]):
                                logger.info(
                                    f"Email {email['id']} already processed, skipping")
                                continue

                            # Process email
                            success = self.process_single_email(email)

                            if not success:
                                logger.error("Stopping due to repeated errors")
                                return

                            time.sleep(1)  # Delay between processing emails

                    # Reset error counter on successful check
                    consecutive_errors = 0

                    # Show escalated tickets summary
                    escalated = self.db.get_escalated_threads()
                    if escalated:
                        logger.info(f"\n📊 Escalated Tickets: {len(escalated)}")
                        for ticket in escalated[:5]:
                            logger.info(
                                f"  - {ticket['subject'][:50]} from {ticket['sender_email']}")

                    logger.info(
                        f"Waiting {check_interval} seconds until next check...")
                    time.sleep(check_interval)

                except Exception as e:
                    logger.error(f"Error in main loop: {e}", exc_info=True)
                    consecutive_errors += 1

                    # Exponential backoff for retries
                    # Max 60 seconds
                    backoff_time = min(2 ** consecutive_errors, 60)

                    if consecutive_errors >= max_consecutive_errors:
                        logger.critical(
                            f"Too many consecutive errors ({consecutive_errors}), stopping")
                        break

                    logger.warning(f"Retrying in {backoff_time} seconds...")
                    time.sleep(backoff_time)

        except KeyboardInterrupt:
            logger.info("\n" + "=" * 60)
            logger.info("Shutting down gracefully...")
            logger.info("=" * 60)
        finally:
            # Always perform cleanup
            self.shutdown()


def main():
    """Main entry point with signal handling"""
    system = MailAutomationSystem()

    def signal_handler(signum, frame):
        """Handle shutdown signals gracefully"""
        logger.info(f"Received signal {signum}, initiating shutdown...")
        system.shutdown_requested = True

    # Register signal handlers for graceful shutdown
    try:
        signal.signal(signal.SIGINT, signal_handler)  # Ctrl+C
        signal.signal(signal.SIGTERM, signal_handler)  # Termination signal
    except ValueError:
        # signal.signal may not work on Windows for all signals
        logger.warning("Signal handling not fully supported on this platform")

    try:
        # Changed from 30 to 60 seconds for rate limiting
        system.run_loop(check_interval=60)
    except Exception as e:
        logger.critical(f"Critical error in main: {e}", exc_info=True)
        system.shutdown()
        sys.exit(1)


if __name__ == "__main__":
    main()
