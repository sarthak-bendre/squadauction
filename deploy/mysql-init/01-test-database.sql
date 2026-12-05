-- Runs once, when the MySQL volume is first created.
-- A separate database for the automated test suite, owned by the application user.
CREATE DATABASE IF NOT EXISTS squadauction_test CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
GRANT ALL PRIVILEGES ON squadauction_test.* TO 'squad'@'%';
FLUSH PRIVILEGES;
