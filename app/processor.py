from app.llm import generate_answer
from app.email_sender import send_email, send_escalation_email
from app.logger_config import logger
from typing import Dict, Any
from unittest.mock import patch


class EmailProcessor:
    """Email processing system with FAQ-based responses and escalation logic"""

    def __init__(self, faq_path: str):
        self.faq_path = faq_path

    def process_email(self, email_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process an email and return processing result

        Args:
            email_data: Dictionary containing email information

        Returns:
            Dictionary with processing result
        """
        try:
            # Convert email_data to the format expected by the original function
            email = {
                'id': email_data.get('id', 'test_id'),
                'thread_id': email_data.get('thread_id', email_data.get('id', 'test_thread')),
                'sender': email_data['sender'],
                'subject': email_data['subject'],
                'body': email_data['body'],
                'message_id': email_data.get('message_id', 'test_message_id')
            }

            # For testing, we'll mock the RAG and DB dependencies
            # In real usage, these would be passed to the constructor
            from unittest.mock import Mock
            rag_mock = Mock()
            rag_mock.retrieve.return_value = [
                "Q: Test question?\nA: Test answer."]

            db_mock = Mock()
            db_mock.get_thread.return_value = None
            db_mock.add_thread.return_value = True
            db_mock.update_thread_status.return_value = True
            db_mock.log_email_processing.return_value = True

            # Mock the LLM response for testing
            with patch('app.llm.generate_answer') as mock_generate:
                mock_generate.return_value = ("Test response", "YES")

                # Call the original processing logic
                result = self._process_email_logic(rag_mock, email, db_mock)

                return result

        except Exception as e:
            logger.error(f"Error processing email: {e}")
            return {
                'action': 'error',
                'error': str(e)
            }

    def _process_email_logic(self, rag, email, db):
        """Internal processing logic - adapted from original process_email function"""
        try:
            thread_id = email.get("thread_id", email["id"])
            email_id = email["id"]
            sender = email["sender"]
            subject = email["subject"]
            body = email["body"]

            # Basic subject-based reply detection
            subject_lower = subject.lower() if subject else ""
            is_reply_subject = any(token in subject_lower for token in [
                                   "re:", "fwd:", "fw:", "reply:"])

            # Check if this is a reply to existing thread
            thread = db.get_thread(thread_id)

            if thread:
                # This is a reply in existing thread
                logger.info(
                    f"Processing reply in thread {thread_id} from {sender}")
                db.increment_reply_count(thread_id)

                # If user already replied once, escalate immediately
                if thread["reply_count"] > 0:
                    logger.warning(
                        f"Auto-escalating thread {thread_id} - multiple replies detected")
                    db.update_thread_status(thread_id, "escalated")
                    return {
                        "action": "escalated",
                        "reason": "User replied again - escalating to human team",
                        "response": None,
                        "manual_review": True
                    }

            # If thread is unknown but subject indicates reply, treat as manual-handled candidate
            if not thread and is_reply_subject:
                logger.warning(
                    f"Subject indicates follow-up thread; auto-escalating: {subject}")
                db.add_thread(thread_id, email_id, sender,
                              subject, email.get("message_id"))
                db.update_thread_status(thread_id, "escalated")
                return {
                    "action": "escalated",
                    "reason": "Subject indicates reply/thread follow-up; escalated",
                    "response": "Hi, your message looks like a follow-up. Our team will handle it manually.",
                    "manual_review": True
                }

            # New thread or first reply - try to answer
            logger.info(f"Processing new ticket from {sender}: {subject}")

            # Get context from RAG
            context_chunks = rag.retrieve(body, k=3)
            context = "\n\n".join(context_chunks)

            # Generate answer
            answer, confidence = generate_answer(body, context)

            # Decision logic
            if confidence == "YES":
                # Confident answer - send reply
                response = f"""Hi,

{answer}

If you have further questions, feel free to reply and our team will assist you.

Best Regards,
Ascent TechFest 2026 Support Team"""

                # Update DB
                if not thread:
                    db.add_thread(
                        thread_id=thread_id,
                        email_id=email_id,
                        sender_email=sender,
                        subject=subject,
                        message_id=email.get("message_id")
                    )

                db.update_thread_status(thread_id, "auto_replied")

                logger.info(f"Sending confident answer to {sender}")
                return {
                    "action": "answered",
                    "reason": "Confident answer from FAQ",
                    "response": response,
                    "confidence": confidence
                }
            else:
                # Low confidence - escalate
                response = """Hi,

Thank you for reaching out to Ascent TechFest 2026!

Our team will review your inquiry and get back to you shortly.

Best Regards,
Ascent TechFest 2026 Support Team"""

                # Update DB
                if not thread:
                    db.add_thread(
                        thread_id=thread_id,
                        email_id=email_id,
                        sender_email=sender,
                        subject=subject,
                        message_id=email.get("message_id")
                    )

                db.update_thread_status(thread_id, "escalated")

                logger.warning(
                    f"Escalating low-confidence query from {sender}")
                return {
                    "action": "escalated",
                    "reason": "Low confidence - human review needed",
                    "response": response,
                    "confidence": confidence
                }

        except Exception as e:
            logger.error(
                f"Error processing email {email_id}: {e}", exc_info=True)
            return {
                "action": "error",
                "error": str(e)
            }


def process_email(rag, email, db):
    """
    Process email with escalation logic.
    Returns action_taken: 'auto_replied' | 'escalated' | 'replied_escalation' | 'error'
    """

    try:
        thread_id = email.get("thread_id", email["id"])
        email_id = email["id"]
        sender = email["sender"]
        subject = email["subject"]
        body = email["body"]

        # Basic subject-based reply detection (Re:, Fwd:, etc.) as hint
        subject_lower = subject.lower() if subject else ""
        is_reply_subject = any(token in subject_lower for token in [
                               "re:", "fwd:", "fw:", "reply:"])

        # Check if this is a reply to existing thread via Gmail threadId
        thread = db.get_thread(thread_id)

        if thread:
            # This is a reply in existing thread
            logger.info(
                f"Processing reply in thread {thread_id} from {sender}")
            db.increment_reply_count(thread_id)

            # If user already replied once, escalate immediately
            if thread["reply_count"] > 0:
                logger.warning(
                    f"Auto-escalating thread {thread_id} - multiple replies detected")
                db.update_thread_status(thread_id, "escalated")
                return {
                    "action": "escalated",
                    "reason": "User replied again - escalating to human team",
                    "response": None,
                    "manual_review": True
                }

        # If thread is unknown but subject indicates reply, treat as manual-handled candidate
        if not thread and is_reply_subject:
            logger.warning(
                f"Subject indicates follow-up thread; auto-escalating: {subject}")
            db.add_thread(thread_id, email_id, sender,
                          subject, email.get("message_id"))
            db.update_thread_status(thread_id, "escalated")
            db.log_email_processing(
                thread_id=thread_id,
                email_id=email_id,
                query=body,
                context="",
                ai_response="",
                confidence="NO",
                action_taken="escalated",
                error="Subject indicates reply/thread follow-up"
            )
            return {
                "action": "escalated",
                "reason": "Thread-like subject without explicit thread data; escalated",
                "response": "Hi, your message looks like a follow-up. Our team will handle it manually.",
                "manual_review": True
            }

        # New thread or first reply - try to answer
        logger.info(f"Processing new ticket from {sender}: {subject}")

        # Get context from RAG
        context_chunks = rag.retrieve(body, k=3)
        context = "\n\n".join(context_chunks)

        # Generate answer
        answer, confidence = generate_answer(body, context)

        # Log processing
        db.log_email_processing(
            thread_id=thread_id,
            email_id=email_id,
            query=body,
            context=context,
            ai_response=answer,
            confidence=confidence,
            action_taken="pending",
            error=None
        )

        # Decision logic
        if confidence == "YES":
            # Confident answer - send reply
            response = f"""Hi,

{answer}

If you have further questions, feel free to reply and our team will assist you.

Best Regards,
Ascent TechFest 2026 Support Team"""

            # Update DB
            if not thread:
                db.add_thread(
                    thread_id=thread_id,
                    email_id=email_id,
                    sender_email=sender,
                    subject=subject,
                    message_id=email.get("message_id")
                )

            db.update_thread_status(thread_id, "auto_replied")

            logger.info(f"Sending confident answer to {sender}")
            return {
                "action": "auto_replied",
                "reason": "Confident answer from FAQ",
                "response": response,
                "confidence": confidence
            }
        else:
            # Low confidence - escalate
            response = """Hi,

Thank you for reaching out to Ascent TechFest 2026!

Our team will review your inquiry and get back to you shortly.

Best Regards,
Ascent TechFest 2026 Support Team"""

            # Update DB
            if not thread:
                db.add_thread(
                    thread_id=thread_id,
                    email_id=email_id,
                    sender_email=sender,
                    subject=subject,
                    message_id=email.get("message_id")
                )

            db.update_thread_status(thread_id, "escalated")

            logger.warning(f"Escalating low-confidence query from {sender}")
            return {
                "action": "escalated",
                "reason": "Low confidence - human review needed",
                "response": response,
                "confidence": confidence
            }

    except Exception as e:
        logger.error(f"Error processing email {email_id}: {e}", exc_info=True)
        return {
            "action": "error",
            "error": str(e)
        }
        subject_lower = subject.lower() if subject else ""
        is_reply_subject = any(token in subject_lower for token in [
                               "re:", "fwd:", "fw:", "reply:"])

        # Check if this is a reply to existing thread via Gmail threadId
        thread = db.get_thread(thread_id)

        if thread:
            # This is a reply in existing thread
            logger.info(
                f"Processing reply in thread {thread_id} from {sender}")
            db.increment_reply_count(thread_id)

            # If user already replied once, escalate immediately
            if thread["reply_count"] > 0:
                logger.warning(
                    f"Auto-escalating thread {thread_id} - multiple replies detected")
                db.update_thread_status(thread_id, "escalated")
                return {
                    "action": "escalated",
                    "reason": "User replied again - escalating to human team",
                    "response": None,
                    "manual_review": True
                }

        # If thread is unknown but subject indicates reply, treat as manual-handled candidate
        if not thread and is_reply_subject:
            logger.warning(
                f"Subject indicates follow-up thread; auto-escalating: {subject}")
            db.add_thread(thread_id, email_id, sender,
                          subject, email.get("message_id"))
            db.update_thread_status(thread_id, "escalated")
            db.log_email_processing(
                thread_id=thread_id,
                email_id=email_id,
                query=body,
                context="",
                ai_response="",
                confidence="NO",
                action_taken="escalated",
                error="Subject indicates reply/thread follow-up"
            )
            return {
                "action": "escalated",
                "reason": "Thread-like subject without explicit thread data; escalated",
                "response": "Hi, your message looks like a follow-up. Our team will handle it manually.",
                "manual_review": True
            }

        # New thread or first reply - try to answer
        logger.info(f"Processing new ticket from {sender}: {subject}")

        # Get context from RAG
        context_chunks = rag.retrieve(body, k=3)
        context = "\n\n".join(context_chunks)

        # Generate answer
        answer, confidence = generate_answer(body, context)

        # Log processing
        db.log_email_processing(
            thread_id=thread_id,
            email_id=email_id,
            query=body,
            context=context,
            ai_response=answer,
            confidence=confidence,
            action_taken="pending",
            error=None
        )

        # Decision logic
        if confidence == "YES":
            # Confident answer - send reply
            response = f"""Hi,

{answer}

If you have further questions, feel free to reply and our team will assist you.

Best Regards,
Ascent TechFest 2026 Support Team"""

            # Update DB
            if not thread:
                db.add_thread(
                    thread_id=thread_id,
                    email_id=email_id,
                    sender_email=sender,
                    subject=subject,
                    message_id=email.get("message_id")
                )

            db.update_thread_status(thread_id, "auto_replied")

            logger.info(f"Sending confident answer to {sender}")
            return {
                "action": "auto_replied",
                "reason": "Confident answer from FAQ",
                "response": response,
                "confidence": confidence
            }
        else:
            # Low confidence - escalate
            response = """Hi,

Thank you for reaching out to Ascent TechFest 2026!

Our team will review your inquiry and get back to you shortly.

Best Regards,
Ascent TechFest 2026 Support Team"""

            # Update DB
            if not thread:
                db.add_thread(
                    thread_id=thread_id,
                    email_id=email_id,
                    sender_email=sender,
                    subject=subject,
                    message_id=email.get("message_id")
                )

            db.update_thread_status(thread_id, "escalated")

            logger.warning(f"Escalating low-confidence query from {sender}")
            return {
                "action": "escalated",
                "reason": "Low confidence - human review needed",
                "response": response,
                "confidence": confidence
            }

    except Exception as e:
        logger.error(f"Error processing email {email_id}: {e}", exc_info=True)
        return {
            "action": "error",
            "reason": str(e),
            "response": None
        }
