-- Rules that apply equally to diagnoses, prescriptions and results, written once.

CREATE TABLE event_verdict AS
WITH event AS (
    SELECT 'conditions' AS file, line, PATIENT, CODE, START AS day_text FROM raw_conditions
    UNION ALL
    SELECT 'medications', line, PATIENT, CODE, START FROM raw_medications
    UNION ALL
    SELECT 'observations', line, PATIENT, CODE, DATE FROM raw_observations
),
dated AS (
    SELECT e.*, calendar_date(day_text) AS event_date
    FROM event e ANTI JOIN repeat_row d USING (file, line)
)
SELECT
    e.file, e.line, e.event_date,
    age_on(p.birth_date, e.event_date) AS age_years,
    coalesce(e.event_date > p.death_date, false) AS after_death,
    CASE
        WHEN e.PATIENT IS NULL OR e.CODE IS NULL OR e.day_text IS NULL THEN 'missing_key_field'
        WHEN e.event_date IS NULL THEN 'impossible_date'
        WHEN e.event_date > (SELECT as_of FROM config)
            OR e.event_date < (SELECT earliest_date FROM config) THEN 'date_out_of_range'
        WHEN p.raw_id IS NULL AND e.PATIENT IN (SELECT Id FROM raw_patients WHERE Id IS NOT NULL)
            THEN 'patient_was_rejected'
        WHEN p.raw_id IS NULL THEN 'unknown_patient'
        WHEN e.event_date < p.birth_date THEN 'before_birth'
    END AS reject_rule,
    CASE
        WHEN e.PATIENT IS NULL THEN 'PATIENT'
        WHEN e.CODE IS NULL THEN 'CODE'
        WHEN e.event_date IS NULL OR p.raw_id IS NOT NULL OR e.event_date > (SELECT as_of FROM config)
            OR e.event_date < (SELECT earliest_date FROM config)
            THEN if(e.file = 'observations', 'DATE', 'START')
        ELSE 'PATIENT'
    END AS field
FROM dated e LEFT JOIN clean_patient p ON p.raw_id = e.PATIENT;

INSERT INTO issue SELECT file, line, reject_rule, field
FROM event_verdict WHERE reject_rule IS NOT NULL;

-- One name per code: the wording used most often. Codes shared by two tests keep both names.
CREATE TABLE code_name AS
WITH wording AS (
    SELECT 'conditions' AS file, CODE, DESCRIPTION, count(*) AS n FROM raw_conditions GROUP BY ALL
    UNION ALL
    SELECT 'medications', CODE, DESCRIPTION, count(*) FROM raw_medications GROUP BY ALL
    UNION ALL
    SELECT 'reasons', REASONCODE, REASONDESCRIPTION, count(*) FROM raw_medications GROUP BY ALL
    UNION ALL
    SELECT 'observations', CODE, DESCRIPTION, count(*) FROM raw_observations
    WHERE CODE NOT IN (SELECT code FROM shared_code) GROUP BY ALL
)
SELECT file, CODE AS code, DESCRIPTION AS name FROM wording
WHERE CODE IS NOT NULL
QUALIFY row_number() OVER (PARTITION BY file, CODE ORDER BY n DESC, DESCRIPTION) = 1;
