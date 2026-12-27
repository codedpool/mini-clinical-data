-- One trustworthy row per patient, still under the raw ID. Names and addresses stop here.

CREATE TABLE patient_verdict AS
WITH candidate AS (
    SELECT *, calendar_date(BIRTHDATE) AS birth
    FROM raw_patients
    WHERE line NOT IN (SELECT line FROM repeat_row WHERE file = 'patients')
)
SELECT
    line, Id, birth,
    CASE
        WHEN Id IS NULL OR BIRTHDATE IS NULL THEN 'missing_key_field'
        WHEN birth IS NULL THEN 'impossible_date'
        WHEN birth > (SELECT as_of FROM config) OR birth < (SELECT earliest_date FROM config)
            THEN 'date_out_of_range'
        WHEN count(*) OVER (PARTITION BY Id) > 1 THEN 'conflicting_patient_rows'
    END AS reject_rule
FROM candidate;

INSERT INTO issue
SELECT 'patients', line, reject_rule,
    CASE reject_rule WHEN 'conflicting_patient_rows' THEN 'Id'
                     WHEN 'missing_key_field' THEN if(Id IS NULL, 'Id', 'BIRTHDATE')
                     ELSE 'BIRTHDATE' END
FROM patient_verdict WHERE reject_rule IS NOT NULL;

CREATE TABLE clean_patient AS
SELECT
    r.line, r.Id AS raw_id, v.birth AS birth_date,
    CASE WHEN calendar_date(DEATHDATE) BETWEEN v.birth AND (SELECT as_of FROM config)
        THEN calendar_date(DEATHDATE) END AS death_date,
    DEATHDATE IS NOT NULL AS death_was_given,
    CASE upper(left(GENDER, 1)) WHEN 'F' THEN 'F' WHEN 'M' THEN 'M' ELSE 'unknown' END AS sex,
    coalesce(lower(RACE), 'unknown') AS race,
    CASE lower(ETHNICITY) WHEN 'hispanic' THEN 'hispanic' WHEN 'nonhispanic' THEN 'nonhispanic'
        ELSE 'unknown' END AS ethnicity,
    coalesce(FIRST, LAST, MAIDEN) IS NOT NULL AS has_name,
    ADDRESS IS NOT NULL AS has_address,
    SSN IS NOT NULL AS has_ssn,
    DRIVERS IS NOT NULL AS has_drivers,
    PASSPORT IS NOT NULL AS has_passport
FROM raw_patients r JOIN patient_verdict v USING (line)
WHERE v.reject_rule IS NULL;

INSERT INTO issue
SELECT 'patients', line, 'death_date_unusable', 'DEATHDATE'
FROM clean_patient WHERE death_was_given AND death_date IS NULL;

CREATE TABLE rare_race AS
SELECT race FROM clean_patient WHERE race NOT IN ('other', 'unknown')
GROUP BY race HAVING count(*) < (SELECT min_group FROM config);

INSERT INTO issue
SELECT 'patients', line, 'rare_race_grouped', 'RACE'
FROM clean_patient WHERE race IN (FROM rare_race);

UPDATE clean_patient SET race = 'other' WHERE race IN (FROM rare_race);
