# Integration Tests for Ascent Mail Automation System

from app.utils import load_faq_content
from app.rag import FAQRetriever
from app.processor import EmailProcessor
from app.main import MailAutomationSystem
import pytest
import os
import tempfile
import shutil
from unittest.mock import Mock, patch, MagicMock
import sys

# Add app directory to path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.insert(0, parent_dir)


class TestEmailProcessor:
    """Test email processing logic"""

    def setup_method(self):
        """Set up test fixtures"""
        self.temp_dir = tempfile.mkdtemp()
        self.faq_path = os.path.join(self.temp_dir, "faq.txt")

        # Create a sample FAQ file
        with open(self.faq_path, 'w') as f:
            f.write(
                "Q: What is the event timing?\nA: The event starts at 9 AM and ends at 5 PM.\n\n")

    def teardown_method(self):
        """Clean up test fixtures"""
        shutil.rmtree(self.temp_dir)

    @patch('app.processor.get_llm_response')
    @patch('app.processor.send_escalation_email')
    def test_process_email_faq_answer(self, mock_escalation, mock_llm):
        """Test processing email that can be answered from FAQ"""
        # Mock LLM response
        mock_llm.return_value = "The event starts at 9 AM and ends at 5 PM."

        processor = EmailProcessor(self.faq_path)

        email_data = {
            'sender': 'test@example.com',
            'subject': 'Event timing question',
            'body': 'When does the event start?'
        }

        result = processor.process_email(email_data)

        assert result['action'] == 'answered'
        assert '9 AM' in result['response']
        mock_escalation.assert_not_called()

    @patch('app.processor.get_llm_response')
    @patch('app.processor.send_escalation_email')
    def test_process_email_escalation(self, mock_escalation, mock_llm):
        """Test processing email that requires escalation"""
        # Mock LLM response with uncertainty
        mock_llm.return_value = "I'm not sure about this specific detail."

        processor = EmailProcessor(self.faq_path)

        email_data = {
            'sender': 'test@example.com',
            'subject': 'Complex question',
            'body': 'Can you help with something very specific?'
        }

        result = processor.process_email(email_data)

        assert result['action'] == 'escalated'
        mock_escalation.assert_called_once()


class TestFAQRetriever:
    """Test FAQ retrieval system"""

    def setup_method(self):
        """Set up test fixtures"""
        self.temp_dir = tempfile.mkdtemp()
        self.faq_path = os.path.join(self.temp_dir, "faq.txt")

        # Create a sample FAQ file
        with open(self.faq_path, 'w') as f:
            f.write(
                "Q: What is the registration process?\nA: Register online at the website.\n\n")
            f.write(
                "Q: Where is the venue?\nA: The venue is located at Main Campus.\n\n")

    def teardown_method(self):
        """Clean up test fixtures"""
        shutil.rmtree(self.temp_dir)

    def test_load_faq_content(self):
        """Test loading FAQ content from file"""
        content = load_faq_content(self.faq_path)
        assert len(content) == 2
        assert "registration process" in content[0].lower()
        assert "venue" in content[1].lower()

    def test_faq_retrieval(self):
        """Test FAQ retrieval functionality"""
        retriever = FAQRetriever(self.faq_path)

        # Test retrieval
        query = "How do I register?"
        results = retriever.retrieve_relevant_faqs(query, top_k=1)

        assert len(results) == 1
        assert "registration" in results[0]['content'].lower()

    def test_faq_retrieval_no_match(self):
        """Test FAQ retrieval with no relevant matches"""
        retriever = FAQRetriever(self.faq_path)

        query = "What is the meaning of life?"
        results = retriever.retrieve_relevant_faqs(query, top_k=1)

        # Should still return results but with low similarity
        assert len(results) == 1
        assert results[0]['similarity'] < 0.5  # Low similarity expected


class TestMailAutomationSystem:
    """Test main automation system"""

    def setup_method(self):
        """Set up test fixtures"""
        self.temp_dir = tempfile.mkdtemp()
        self.faq_path = os.path.join(self.temp_dir, "faq.txt")

        # Create a sample FAQ file
        with open(self.faq_path, 'w') as f:
            f.write("Q: What time does it start?\nA: Starts at 9 AM.\n\n")

    def teardown_method(self):
        """Clean up test fixtures"""
        shutil.rmtree(self.temp_dir)

    @patch('app.main.authenticate_gmail')
    @patch('app.main.EmailDatabase')
    @patch('app.main.EmailProcessor')
    @patch('app.main.time.sleep')
    def test_system_initialization(self, mock_sleep, mock_processor, mock_db, mock_auth):
        """Test system initialization"""
        mock_auth.return_value = Mock()
        mock_db.return_value = Mock()
        mock_processor.return_value = Mock()

        system = MailAutomationSystem(faq_path=self.faq_path)

        assert system.service is not None
        assert system.db is not None
        assert system.processor is not None

    @patch('app.main.authenticate_gmail')
    @patch('app.main.EmailDatabase')
    @patch('app.main.EmailProcessor')
    @patch('app.main.logger')
    def test_graceful_shutdown(self, mock_logger, mock_processor, mock_db, mock_auth):
        """Test graceful shutdown functionality"""
        mock_auth.return_value = Mock()
        mock_db.return_value = Mock()
        mock_processor.return_value = Mock()

        system = MailAutomationSystem(faq_path=self.faq_path)

        # Test shutdown
        system.shutdown()

        # Verify cleanup was called
        mock_db.return_value.close.assert_called_once()
        mock_logger.info.assert_called()


class TestEndToEnd:
    """End-to-end integration tests"""

    def setup_method(self):
        """Set up test fixtures"""
        self.temp_dir = tempfile.mkdtemp()
        self.faq_path = os.path.join(self.temp_dir, "faq.txt")

        # Create a comprehensive FAQ file
        with open(self.faq_path, 'w') as f:
            f.write(
                "Q: What is the event timing?\nA: The event starts at 9 AM and ends at 5 PM.\n\n")
            f.write("Q: How to register?\nA: Register online at our website.\n\n")
            f.write("Q: Where is the venue?\nA: Main Campus Building A.\n\n")

    def teardown_method(self):
        """Clean up test fixtures"""
        shutil.rmtree(self.temp_dir)

    @patch('app.processor.get_llm_response')
    @patch('app.processor.send_email')
    def test_complete_email_workflow(self, mock_send_email, mock_llm):
        """Test complete email processing workflow"""
        # Mock confident LLM response
        mock_llm.return_value = "The event starts at 9 AM and ends at 5 PM."

        processor = EmailProcessor(self.faq_path)

        # Simulate incoming email
        email_data = {
            'sender': 'student@university.edu',
            'subject': 'Event timing question',
            'body': 'When does the tech fest start and end?'
        }

        # Process the email
        result = processor.process_email(email_data)

        # Verify the workflow
        assert result['action'] == 'answered'
        assert result['confidence'] > 0.7
        assert '9 AM' in result['response']
        assert '5 PM' in result['response']

        # Verify email was sent
        mock_send_email.assert_called_once()


if __name__ == "__main__":
    pytest.main([__file__])
