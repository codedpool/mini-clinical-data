-- A stop date is optional information: a bad one is blanked, never a reason to lose the row.
CREATE MACRO usable_stop(start_text, stop_text) AS
    CASE WHEN NOT is_before(stop_text, start_text) THEN calendar_date(stop_text) END;

CREATE TABLE clean_condition AS
SELECT
    r.line, r.PATIENT AS raw_id, r.ENCOUNTER AS raw_encounter,
    v.event_date AS start_date, usable_stop(r.START, r.STOP) AS stop_date,
    r.CODE AS code, n.name, v.age_years, v.after_death
FROM raw_conditions r
JOIN event_verdict v ON v.file = 'conditions' AND v.line = r.line AND v.reject_rule IS NULL
LEFT JOIN code_name n ON n.file = 'conditions' AND n.code = r.CODE;

-- drug_generic comes from drugs.csv, or from the description when the code is new (see drugs.py).
CREATE TABLE clean_medication AS
SELECT
    r.line, r.PATIENT AS raw_id, r.ENCOUNTER AS raw_encounter, r.PAYER AS raw_payer,
    v.event_date AS start_date, usable_stop(r.START, r.STOP) AS stop_date,
    r.CODE AS code, n.name AS product_name, g.ingredients, g.source AS generic_source,
    try_cast(r.DISPENSES AS INTEGER) AS dispenses,
    r.REASONCODE AS reason_code, reason.name AS reason_name,
    row_number() OVER (PARTITION BY r.PATIENT, r.CODE, r.START ORDER BY r.line) > 1 AS near_repeat,
    v.age_years, v.after_death
FROM raw_medications r
JOIN event_verdict v ON v.file = 'medications' AND v.line = r.line AND v.reject_rule IS NULL
LEFT JOIN code_name n ON n.file = 'medications' AND n.code = r.CODE
LEFT JOIN code_name reason ON reason.file = 'reasons' AND reason.code = r.REASONCODE
LEFT JOIN drug_generic g
    ON g.code = r.CODE AND g.description IS NOT DISTINCT FROM r.DESCRIPTION;

INSERT INTO issue
WITH span AS (
    SELECT 'conditions' AS file, line, START, STOP FROM raw_conditions
    UNION ALL
    SELECT 'medications', line, START, STOP FROM raw_medications
)
SELECT file, line,
    if(calendar_date(STOP) IS NULL, 'stop_date_unreadable', 'stop_before_start'), 'STOP'
FROM span JOIN event_verdict v USING (file, line)
WHERE v.reject_rule IS NULL AND STOP IS NOT NULL
    AND (calendar_date(STOP) IS NULL OR is_before(STOP, START));

INSERT INTO issue SELECT 'medications', line, 'near_repeat_prescription', NULL
FROM clean_medication WHERE near_repeat;

INSERT INTO issue SELECT 'medications', line,
    if(generic_source = 'description', 'drug_name_from_description', 'drug_name_unmapped'),
    'DESCRIPTION'
FROM clean_medication WHERE generic_source <> 'drugs.csv';
