import base64
import re
import time
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from app.logger_config import logger


def get_service(creds):
    return build('gmail', 'v1', credentials=creds)


def extract_email_address(email_string: str) -> str:
    """Extract email address from 'Name <email@domain.com>' format"""
    if not email_string or not email_string.strip():
        return ""

    match = re.search(r'<(.+?)>', email_string)
    if match:
        return match.group(1)

    # If no angle brackets found, check if the entire string looks like an email
    email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if re.match(email_pattern, email_string.strip()):
        return email_string.strip()

    return ""


def is_auto_sender(sender_email: str, sender_name: str = "", subject: str = "") -> bool:
    """Return True if sender is auto-generated or no-reply type."""
    blocked_domains = [
        # No-reply variations
        r"no-reply@",
        r"noreply@",
        r"donotreply@",
        r"do-not-reply@",

        # System and daemon
        r"mailer-daemon@",
        r"postmaster@",
        r"bounce@",
        r"return-path@",
        r"blackhole@",
        r"system@",
        r"autoresponder@",

        # Generic contact
        r"contact@",
        r"info@",
        r"admin@",
        r"support@",
        r"help@",
        r"service@",
        r"mail@",
        r"email@",

        # Notifications and alerts
        r"notification@",
        r"notifications@",
        r"notify@",
        r"alert@",
        r"alerts@",
        r"update@",
        r"updates@",
        r"message@",
        r"messages@",
        r"news@",
        r"newsletter@",

        # Social media and platforms
        r"facebookmail.com",
        r"twitter.com",
        r"instagram.com",
        r"linkedin.com",
        r"youtube.com",
        r"tiktok.com",
        r"snapchat.com",
        r"whatsapp.com",

        # Common service domains
        r"amazon.com",
        r"netflix.com",
        r"spotify.com",
        r"uber.com",
        r"lyft.com",
        r"paypal.com",
        r"stripe.com",
        r"shopify.com",

        # Banking and financial
        r"bank@",
        r"credit@",
        r"payment@",
        r"billing@",
        r"invoice@",
        r"receipt@",

        # Marketing and promotional
        r"marketing@",
        r"promo@",
        r"advertisement@",
        r"campaign@",

        # Security and verification
        r"security@",
        r"verify@",
        r"verification@",
        r"confirm@",
        r"confirmation@",

        # Account and login
        r"account@",
        r"login@",
        r"signin@",
        r"signup@",
        r"register@",
        r"registration@",

        # Order and shipping
        r"order@",
        r"shipping@",
        r"delivery@",
        r"tracking@",
        r"package@",

        # Survey and feedback
        r"survey@",
        r"feedback@",
        r"review@",

        # Event and calendar
        r"event@",
        r"calendar@",
        r"reminder@",
        r"invite@",
        r"invitation@",
    ]

    # Check all input fields
    all_text = f"{sender_email} {sender_name} {subject}".strip().lower()

    for b in blocked_domains:
        if b in all_text:
            logger.debug(f"Blocked auto-sender: {sender_email} (matched: {b})")
            return True

    # Additional heuristics for notification-like content
    notification_keywords = [
        "notification", "alert", "update", "message", "digest",
        "summary", "weekly", "monthly", "daily", "news", "newsletter",
        "reminder", "invite", "invitation", "verification", "confirmation"
    ]

    # If sender name contains notification keywords, likely auto-generated
    sender_name_lower = sender_name.lower()
    for keyword in notification_keywords:
        # Short names
        if keyword in sender_name_lower and len(sender_name_lower.split()) <= 5:
            logger.debug(
                f"Blocked based on sender name keyword: {sender_name} ({keyword})")
            return True

    return False


def extract_body(payload: dict) -> str:
    """Extract body from email payload (handles multipart emails)"""
    try:
        # Handle simple text emails
        if 'data' in payload.get('body', {}):
            return base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')

        # Handle multipart emails
        parts = payload.get('parts', [])
        body = ""

        for part in parts:
            mime_type = part.get('mimeType', '')

            # Prioritize text/plain
            if mime_type == 'text/plain':
                if 'data' in part.get('body', {}):
                    body = base64.urlsafe_b64decode(
                        part['body']['data']).decode('utf-8', errors='ignore')
                    break

            # Fall back to text/html if no plain text
            elif mime_type == 'text/html' and not body:
                if 'data' in part.get('body', {}):
                    html_body = base64.urlsafe_b64decode(
                        part['body']['data']).decode('utf-8', errors='ignore')
                    # Simple HTML stripping
                    body = re.sub('<[^<]+?>', '', html_body)

            # Handle nested parts (multipart/alternative)
            elif 'parts' in part:
                nested_body = extract_body(part)
                if nested_body:
                    body = nested_body
                    break

        return body.strip()

    except Exception as e:
        logger.warning(f"Error extracting body: {e}")
        return ""


def read_emails(service, unread_only: bool = True):
    """Read emails from Gmail with thread tracking and input validation"""
    try:
        if not service:
            logger.error("Gmail service not provided")
            return []

        # Get unread emails
        query = 'is:unread' if unread_only else ''
        results = service.users().messages().list(
            userId='me', q=query, maxResults=10).execute()

        if not results:
            logger.warning("Empty response from Gmail API")
            return []

        messages = results.get('messages', [])

        if not messages:
            logger.info("No messages found in Gmail API response")
            return []

        emails = []

        for msg in messages:
            try:
                # Validate message structure
                if not isinstance(msg, dict) or 'id' not in msg:
                    logger.warning(f"Invalid message structure: {msg}")
                    continue

                m = service.users().messages().get(
                    userId='me', id=msg['id'], format='full').execute()

                # Validate response structure
                if not m or 'payload' not in m:
                    logger.warning(f"Invalid message response for {msg['id']}")
                    continue

                payload = m['payload']

                # Validate payload structure
                if not isinstance(payload, dict) or 'headers' not in payload:
                    logger.warning(
                        f"Invalid payload structure for {msg['id']}")
                    continue

                headers = payload['headers']

                # Validate headers is a list
                if not isinstance(headers, list):
                    logger.warning(
                        f"Invalid headers structure for {msg['id']}")
                    continue

                # Extract headers with validation
                subject = next(
                    (h.get('value', 'No Subject') for h in headers if h.get('name') == 'Subject'), 'No Subject')
                sender_raw = next(
                    (h.get('value', '') for h in headers if h.get('name') == 'From'), '')

                # Validate extracted values
                if not sender_raw:
                    logger.warning(
                        f"No sender found for email {msg['id']}, skipping")
                    continue

                sender_email = extract_email_address(sender_raw)

                # Validate email extraction
                if not sender_email or '@' not in sender_email:
                    logger.warning(
                        f"Invalid sender email extracted: {sender_email}")
                    continue

                message_id = next(
                    (h.get('value', '') for h in headers if h.get('name') == 'Message-ID'), '')

                # Use threadId from Gmail
                thread_id = m.get('threadId', msg.get('id'))

                if not thread_id:
                    logger.warning(
                        f"No thread ID for email {msg['id']}, skipping")
                    continue

                # Skip automated no-reply style senders
                if is_auto_sender(sender_email, sender_raw, subject):
                    logger.info(
                        f"Skipping auto-generated sender: {sender_email}")
                    continue

                # Extract body
                body = extract_body(payload)

                if body:  # Only add emails with content
                    emails.append({
                        "id": msg['id'],
                        "thread_id": thread_id,
                        "subject": subject,
                        "sender": sender_email,
                        "sender_name": sender_raw,
                        "body": body,
                        "message_id": message_id
                    })
                    logger.info(
                        f"Read email from {sender_email}: {subject[:50]}")
                else:
                    logger.warning(
                        f"Email {msg['id']} has empty body, skipping")

            except Exception as e:
                logger.error(
                    f"Error reading email {msg.get('id', 'unknown')}: {e}")
                continue

        return emails

    except Exception as e:
        logger.error(f"Error fetching emails: {e}")
        return []


def mark_as_read(service, email_id: str):
    """Mark email as read with timeout and retry logic"""
    max_retries = 3
    retry_count = 0

    while retry_count < max_retries:
        try:
            service.users().messages().modify(
                userId='me',
                id=email_id,
                body={'removeLabelIds': ['UNREAD']}
            ).execute()
            logger.debug(f"Marked email {email_id} as read")
            return True
        except Exception as e:
            retry_count += 1
            if retry_count < max_retries:
                logger.warning(
                    f"Error marking email as read (retry {retry_count}/{max_retries}): {e}")
                time.sleep(1 * retry_count)  # Exponential backoff
            else:
                logger.error(
                    f"Failed to mark email {email_id} as read after {max_retries} retries: {e}")
                return False
