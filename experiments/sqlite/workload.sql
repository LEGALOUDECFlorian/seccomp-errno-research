.bail on

PRAGMA journal_mode=WAL;
PRAGMA synchronous=FULL;

CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    content TEXT NOT NULL
);

BEGIN TRANSACTION;

WITH RECURSIVE compteur(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM compteur WHERE n < 1000
)
INSERT INTO documents (id, content)
SELECT n, printf('%01024d', n)
FROM compteur;

COMMIT;

SELECT COUNT(*) FROM documents;

PRAGMA wal_checkpoint(TRUNCATE);
PRAGMA integrity_check;