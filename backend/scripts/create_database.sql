CREATE DATABASE IF NOT EXISTS resume_rag
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS resume_rag_test
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'rag_app'@'localhost'
  IDENTIFIED BY 'CHANGE_ME_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON resume_rag.*      TO 'rag_app'@'localhost';
GRANT ALL PRIVILEGES ON resume_rag_test.* TO 'rag_app'@'localhost';
FLUSH PRIVILEGES;
