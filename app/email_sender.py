import base64
import re
import time
from email.mime.text import MIMEText
from app.logger_config import logger
from app.config import ESCALATION_EMAIL


def validate_email_address(email: str) -> bool:
    """Validate email address format"""
    if not email or not isinstance(email, str):
        return False

    # Basic email regex pattern
    email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(email_pattern, email.strip()))


def send_email(service, to: str, subject: str, message_text: str, thread_id: str = None, in_reply_to: str = None):
    """Send email with optional thread/reply support and validation"""
    try:
        # Validate inputs
        if not service:
            raise ValueError("Gmail service not provided")

        if not to or not validate_email_address(to):
            raise ValueError(f"Invalid recipient email address: {to}")

        if not subject or not isinstance(subject, str):
            raise ValueError("Invalid subject provided")

        if not message_text or not isinstance(message_text, str):
            raise ValueError("Invalid message text provided")

        if len(message_text.strip()) == 0:
            raise ValueError("Message text cannot be empty")

        if len(subject.strip()) == 0:
            raise ValueError("Subject cannot be empty")

        message = MIMEText(message_text)

        message['to'] = to.strip()
        message['subject'] = f"Re: {subject.strip()}" if thread_id else subject.strip(
        )

        if in_reply_to:
            if not isinstance(in_reply_to, str) or len(in_reply_to.strip()) == 0:
                raise ValueError("Invalid in_reply_to message ID")
            message['In-Reply-To'] = in_reply_to.strip()
            message['References'] = in_reply_to.strip()

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

        body = {'raw': raw}

        # If replying to thread, include threadId
        if thread_id:
            if not isinstance(thread_id, str) or len(thread_id.strip()) == 0:
                raise ValueError("Invalid thread ID provided")
            body['threadId'] = thread_id.strip()

        service.users().messages().send(
            userId='me',
            body=body
        ).execute()

        logger.info(f"Email sent to {to}: {subject[:50]}")

    except Exception as e:
        logger.error(f"Error sending email to {to}: {e}")
        raise


def send_escalation_email(service, to: str, subject: str, query: str, reason: str = "Unable to answer from FAQ"):
    """Send escalation email to human team with retry logic and comprehensive logging"""
    max_retries = 3
    retry_count = 0

    # Validate inputs
    if not service:
        logger.critical(
            "CRITICAL: Gmail service not available for escalation email")
        return False

    if not validate_email_address(to):
        logger.critical(
            f"CRITICAL: Invalid applicant email for escalation: {to}")
        return False

    if not subject or not isinstance(subject, str):
        logger.critical("CRITICAL: Invalid subject for escalation")
        return False

    if not query or not isinstance(query, str):
        logger.critical("CRITICAL: Invalid query for escalation")
        return False

    escalation_body = f"""
Escalation Notice
=================

This email requires manual review as the AI system is unable to provide a confident answer.

Reason: {reason}
Applicant Email: {to}
Subject: {subject}
Original Query:
{query}
---

Please review and respond to the applicant.
"""

    while retry_count < max_retries:
        try:
            message = MIMEText(escalation_body)
            message['to'] = ESCALATION_EMAIL
            message['subject'] = f"[ESCALATION] {subject}"

            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

            service.users().messages().send(
                userId='me',
                body={'raw': raw}
            ).execute()

            logger.warning(f"Escalation email sent for: {subject}")
            return True

        except Exception as e:
            retry_count += 1
            if retry_count < max_retries:
                logger.warning(
                    f"Error sending escalation email (retry {retry_count}/{max_retries}): {e}")
                time.sleep(2 * retry_count)  # Exponential backoff
            else:
                logger.critical(
                    f"CRITICAL: Failed to send escalation email after {max_retries} retries: {e}")
                logger.critical(
                    f"CRITICAL: MANUAL ESCALATION REQUIRED - Subject: '{subject}' From: '{to}' Reason: '{reason}'")
                logger.critical(
                    f"CRITICAL: Original Query: {query[:200]}{'...' if len(query) > 200 else ''}")
                return False
