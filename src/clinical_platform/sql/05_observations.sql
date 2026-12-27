-- Numbers get one standard unit per test. Text results are kept apart from numbers.

CREATE TABLE result AS
SELECT
    r.line, r.PATIENT, r.CODE, r.DESCRIPTION, r.DATE AS time_text, r.VALUE,
    CASE WHEN isfinite(try_cast(r.VALUE AS DOUBLE)) THEN try_cast(r.VALUE AS DOUBLE) END AS number,
    nullif(lower(r.UNITS), 'null') AS unit_key,
    r.UNITS AS unit_text,
    coalesce(s.unit, r.UNITS) AS label,
    -- With no type given, a result that has a unit is a measurement.
    t.code IS NOT NULL
        OR coalesce(lower(r.TYPE) = 'numeric', nullif(lower(r.UNITS), 'null') IS NOT NULL) AS is_numeric
FROM raw_observations r
JOIN event_verdict v ON v.file = 'observations' AND v.line = r.line AND v.reject_rule IS NULL
LEFT JOIN unit_spelling s ON s.spelling = lower(r.UNITS)
LEFT JOIN lab_test t ON t.code = r.CODE;

-- A test nobody listed gets its most common unit as the standard.
CREATE TABLE unlisted_test AS
SELECT CODE AS code, label AS unit FROM result
WHERE is_numeric AND unit_key IS NOT NULL AND CODE NOT IN (SELECT code FROM lab_test)
GROUP BY CODE, label
QUALIFY row_number() OVER (PARTITION BY CODE ORDER BY count(*) DESC, label) = 1;

INSERT INTO lab_test SELECT code, unit, NULL, NULL FROM unlisted_test;

CREATE TABLE measured AS
WITH labelled AS (
    -- Step 1: which unit is the number really in?
    SELECT r.*, t.unit AS standard_unit, t.low, t.high,
        m.actual IS NOT NULL AS label_was_wrong,
        coalesce(m.actual, r.label) AS actual_unit
    FROM result r
    LEFT JOIN lab_test t ON t.code = r.CODE
    LEFT JOIN unit_mislabelled m
        ON m.code = r.CODE AND m.label = r.label AND r.number BETWEEN m.low AND m.high
    WHERE r.is_numeric
),
converted AS (
    -- Step 2: express it in the standard unit.
    SELECT l.*, c.factor, c.shift,
        c.factor IS NOT NULL AND l.number NOT BETWEEN c.low AND c.high AS input_implausible,
        CASE WHEN l.actual_unit = l.standard_unit THEN l.number
             WHEN c.factor = 1 AND c.shift = 0 THEN l.number
             ELSE round(l.number * c.factor + c.shift, 4) END AS value_number
    FROM labelled l
    LEFT JOIN unit_conversion c
        ON c.code = l.CODE AND c.from_unit = l.actual_unit AND l.actual_unit <> l.standard_unit
)
SELECT *,
    CASE
        WHEN VALUE IS NULL THEN 'blank_result'
        WHEN number IS NULL THEN 'value_not_numeric'
        WHEN unit_key IS NULL THEN 'missing_unit'
        WHEN input_implausible THEN 'value_implausible'
        WHEN value_number IS NULL THEN 'unit_not_convertible'
        WHEN value_number < low OR value_number > high THEN 'value_implausible'
    END AS reject_rule
FROM converted;

CREATE TABLE worded AS
SELECT *, CASE
        WHEN VALUE IS NULL THEN 'blank_result'
        WHEN length(VALUE) > (SELECT max_text_length FROM config) THEN 'waveform_withheld'
    END AS reject_rule,
    count(DISTINCT PATIENT) OVER (PARTITION BY CODE, VALUE)
        < (SELECT min_group FROM config) AS is_rare
FROM result WHERE NOT is_numeric;

INSERT INTO issue
SELECT 'observations', line, reject_rule,
    if(reject_rule IN ('missing_unit', 'unit_not_convertible'), 'UNITS', 'VALUE')
FROM (SELECT line, reject_rule FROM measured UNION ALL SELECT line, reject_rule FROM worded)
WHERE reject_rule IS NOT NULL;

INSERT INTO issue
SELECT 'observations', line, unnest(list_filter([
        if(label_was_wrong, 'unit_label_corrected', NULL),
        if(factor <> 1 OR shift <> 0, 'unit_converted', NULL),
        if(unit_text <> standard_unit AND NOT label_was_wrong
            AND (factor IS NULL OR (factor = 1 AND shift = 0)), 'unit_spelling', NULL),
        if(CODE IN (SELECT code FROM unlisted_test), 'unlisted_lab_test', NULL)
    ], lambda rule: rule IS NOT NULL)), 'UNITS'
FROM measured WHERE reject_rule IS NULL;

INSERT INTO issue SELECT 'observations', line, 'rare_text_masked', 'VALUE'
FROM worded WHERE reject_rule IS NULL AND is_rare;

CREATE TABLE clean_observation AS
WITH kept AS (
    SELECT line, value_number, standard_unit AS unit, NULL AS value_text
    FROM measured WHERE reject_rule IS NULL
    UNION ALL
    SELECT line, NULL, NULL, if(is_rare, '[fewer than 10 patients]', VALUE)
    FROM worded WHERE reject_rule IS NULL
)
SELECT
    k.line, r.PATIENT AS raw_id, r.ENCOUNTER AS raw_encounter, v.event_date AS result_date,
    r.CODE AS code, coalesce(n.name, r.DESCRIPTION) AS name,
    k.value_number, k.unit, k.value_text, v.age_years, v.after_death
FROM kept k
JOIN raw_observations r USING (line)
JOIN event_verdict v ON v.file = 'observations' AND v.line = k.line
LEFT JOIN code_name n ON n.file = 'observations' AND n.code = r.CODE;

INSERT INTO issue
WITH clash AS (
    SELECT PATIENT, CODE, DESCRIPTION, time_text FROM result
    GROUP BY ALL HAVING min(VALUE) <> max(VALUE)
)
SELECT 'observations', line, 'conflicting_same_time', 'VALUE'
FROM result JOIN clash USING (PATIENT, CODE, DESCRIPTION, time_text)
WHERE line IN (SELECT line FROM clean_observation);

INSERT INTO issue SELECT 'conditions', line, 'after_death', 'START'
FROM clean_condition WHERE after_death;
INSERT INTO issue SELECT 'medications', line, 'after_death', 'START'
FROM clean_medication WHERE after_death;
INSERT INTO issue SELECT 'observations', line, 'after_death', 'DATE'
FROM clean_observation WHERE after_death;
