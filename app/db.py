import sqlite3
from datetime import datetime
from typing import Optional, Dict, List
import logging
import threading

logger = logging.getLogger(__name__)


class EmailDatabase:
    def __init__(self, db_path: str = "data/emails.db"):
        self.db_path = db_path
        self._lock = threading.Lock()  # Thread safety
        self.init_db()

    def _get_connection(self):
        """Get thread-safe database connection."""
        conn = sqlite3.connect(self.db_path, timeout=10,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row  # Return rows as dict-like objects
        return conn

    def init_db(self):
        """Initialize database tables"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()

                # Main email tracking table
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS email_threads (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        thread_id TEXT UNIQUE NOT NULL,
                        email_id TEXT UNIQUE NOT NULL,
                        sender_email TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        first_message_id TEXT,
                        status TEXT DEFAULT 'pending',
                        reply_count INTEGER DEFAULT 0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Email processing log
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS email_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        thread_id TEXT NOT NULL,
                        email_id TEXT NOT NULL,
                        query TEXT,
                        context TEXT,
                        ai_response TEXT,
                        confidence TEXT,
                        action_taken TEXT,
                        error TEXT,
                        processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (thread_id) REFERENCES email_threads(thread_id)
                    )
                """)

                # Create index for faster lookups
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_thread_id ON email_threads(thread_id)")
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_email_id ON email_threads(email_id)")
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sender ON email_threads(sender_email)")

                conn.commit()
                logger.info("Database initialized successfully")
            except sqlite3.Error as e:
                logger.error(f"Database initialization error: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()

    def thread_exists(self, thread_id: str) -> bool:
        """Check if thread already exists"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id FROM email_threads WHERE thread_id = ?", (thread_id,))
                result = cursor.fetchone()
                return result is not None
            except sqlite3.Error as e:
                logger.error(f"Error checking thread existence: {e}")
                return False
            finally:
                conn.close()

    def email_exists(self, email_id: str) -> bool:
        """Check if email already processed"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id FROM email_threads WHERE email_id = ?", (email_id,))
                result = cursor.fetchone()
                return result is not None
            except sqlite3.Error as e:
                logger.error(f"Error checking email existence: {e}")
                return False
            finally:
                conn.close()

    def add_thread(self, thread_id: str, email_id: str, sender_email: str, subject: str, message_id: str = None) -> Optional[int]:
        """Add new email thread with proper transaction handling"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO email_threads (thread_id, email_id, sender_email, subject, first_message_id)
                    VALUES (?, ?, ?, ?, ?)
                """, (thread_id, email_id, sender_email, subject, message_id))
                conn.commit()
                thread_id_result = cursor.lastrowid
                logger.info(f"Added new thread: {thread_id}")
                return thread_id_result
            except sqlite3.IntegrityError as e:
                logger.warning(f"Thread {thread_id} already exists: {e}")
                conn.rollback()
                return None
            except sqlite3.Error as e:
                logger.error(f"Database error adding thread: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()

    def increment_reply_count(self, thread_id: str):
        """Increment reply count for thread"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE email_threads 
                    SET reply_count = reply_count + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE thread_id = ?
                """, (thread_id,))
                conn.commit()
                logger.debug(f"Incremented reply count for thread {thread_id}")
            except sqlite3.Error as e:
                logger.error(f"Error incrementing reply count: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()

    def get_thread(self, thread_id: str) -> Optional[Dict]:
        """Get thread details"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM email_threads WHERE thread_id = ?", (thread_id,))
                row = cursor.fetchone()

                if row:
                    return {
                        "id": row[0],
                        "thread_id": row[1],
                        "email_id": row[2],
                        "sender_email": row[3],
                        "subject": row[4],
                        "first_message_id": row[5],
                        "status": row[6],
                        "reply_count": row[7],
                        "created_at": row[8],
                        "updated_at": row[9]
                    }
                return None
            except sqlite3.Error as e:
                logger.error(f"Error getting thread: {e}")
                return None
            finally:
                conn.close()

    def log_email_processing(self, thread_id: str, email_id: str, query: str, context: str,
                             ai_response: str, confidence: str, action_taken: str, error: str = None):
        """Log email processing details with transaction support"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO email_log (thread_id, email_id, query, context, ai_response, confidence, action_taken, error)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (thread_id, email_id, query, context, ai_response, confidence, action_taken, error))
                conn.commit()
                logger.info(
                    f"Logged processing for thread {thread_id}: {action_taken}")
            except sqlite3.Error as e:
                logger.error(f"Error logging email processing: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()

    def update_thread_status(self, thread_id: str, status: str):
        """Update thread status with transaction support"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE email_threads
                    SET status = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE thread_id = ?
                """, (status, thread_id))
                conn.commit()
                logger.info(f"Thread {thread_id} status updated to {status}")
            except sqlite3.Error as e:
                logger.error(f"Error updating thread status: {e}")
                conn.rollback()
                raise
            finally:
                conn.close()

    def get_escalated_threads(self) -> List[Dict]:
        """Get all escalated threads"""
        with self._lock:
            conn = self._get_connection()
            try:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT * FROM email_threads WHERE status = 'escalated' ORDER BY updated_at DESC")
                rows = cursor.fetchall()

                return [
                    {
                        "id": row[0],
                        "thread_id": row[1],
                        "email_id": row[2],
                        "sender_email": row[3],
                        "subject": row[4],
                        "reply_count": row[7]
                    }
                    for row in rows
                ]
            except sqlite3.Error as e:
                logger.error(f"Error getting escalated threads: {e}")
                return []
            finally:
                conn.close()
