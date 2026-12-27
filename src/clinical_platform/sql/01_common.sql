-- Helpers and the issue log. Every rejected, repaired or flagged row ends up in `issue`.

-- The calendar date exactly as written. No time zone conversion. NULL if it is not a real date.
CREATE MACRO calendar_date(s) AS CASE
    WHEN regexp_full_match(
            s, '\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?')
        AND (length(s) = 10 OR try_cast(substr(s, 12, 5) || ':00' AS TIME) IS NOT NULL)
    THEN try_cast(left(s, 10) AS DATE)
END;

-- Compares days first, and clock times only when both sides have one.
CREATE MACRO is_before(a, b) AS
    calendar_date(a) < calendar_date(b)
    OR (calendar_date(a) = calendar_date(b) AND length(a) > 10 AND length(b) > 10
        AND substr(a, 12, 8) < substr(b, 12, 8));

-- Completed years, so someone turns 18 on their 18th birthday and not a day earlier.
CREATE MACRO age_on(birth, day) AS
    year(day) - year(birth)
    - (month(day) * 100 + day(day) < month(birth) * 100 + day(birth))::INTEGER;

CREATE TABLE issue (file VARCHAR, line BIGINT, rule VARCHAR, field VARCHAR);

INSERT INTO issue SELECT file, line, 'malformed_row', NULL FROM malformed;

-- Exact repeats: every column identical. The first copy survives.
CREATE TABLE repeat_row AS
    SELECT 'patients' AS file, unnest(list_sort(lines)[2:]) AS line FROM (
        SELECT * EXCLUDE line, list(line) AS lines FROM raw_patients GROUP BY ALL HAVING count(*) > 1)
    UNION ALL
    SELECT 'conditions', unnest(list_sort(lines)[2:]) FROM (
        SELECT * EXCLUDE line, list(line) AS lines FROM raw_conditions GROUP BY ALL HAVING count(*) > 1)
    UNION ALL
    SELECT 'medications', unnest(list_sort(lines)[2:]) FROM (
        SELECT * EXCLUDE line, list(line) AS lines FROM raw_medications GROUP BY ALL HAVING count(*) > 1)
    UNION ALL
    SELECT 'observations', unnest(list_sort(lines)[2:]) FROM (
        SELECT * EXCLUDE line, list(line) AS lines FROM raw_observations GROUP BY ALL HAVING count(*) > 1);

INSERT INTO issue SELECT file, line, 'exact_duplicate', NULL FROM repeat_row;
