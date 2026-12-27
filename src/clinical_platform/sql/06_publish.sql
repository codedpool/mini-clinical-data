-- The privacy boundary. Only the columns listed here can ever reach researchers: anything new in
-- the raw files stays private until someone adds it on purpose.
--
-- Ages were worked out from the real dates in earlier steps. Dates move by each patient's own
-- secret number of days. Rows are sorted by made-up ID so the raw file order is not revealed.

CREATE TABLE elderly AS
SELECT raw_id FROM clean_patient
WHERE age_on(birth_date, coalesce(death_date, (
    SELECT max(event_date) FROM event_verdict WHERE reject_rule IS NULL
))) >= 90;

INSERT INTO issue SELECT 'patients', line, 'birth_date_hidden_90_plus', 'BIRTHDATE'
FROM clean_patient WHERE raw_id IN (FROM elderly);

CREATE TABLE research.patient AS
SELECT
    k.patient_id,
    if(p.has_name, k.name_id, NULL) AS name_id,
    if(p.has_address, k.address_id, NULL) AS address_id,
    if(p.has_ssn, k.ssn_id, NULL) AS ssn_id,
    if(p.has_drivers, k.drivers_id, NULL) AS drivers_id,
    if(p.has_passport, k.passport_id, NULL) AS passport_id,
    p.sex, p.race, p.ethnicity,
    if(p.raw_id IN (FROM elderly), NULL, p.birth_date + k.shift_days) AS birth_date,
    p.death_date + k.shift_days AS death_date,
    p.raw_id IN (FROM elderly) AS is_90_plus
FROM clean_patient p JOIN patient_key k USING (raw_id)
ORDER BY patient_id;

CREATE TABLE research.condition AS
SELECT
    k.patient_id, e.made_up AS encounter_id,
    c.start_date + k.shift_days AS start_date, c.stop_date + k.shift_days AS stop_date,
    c.code, c.name, least(c.age_years, 90) AS age_years, c.after_death
FROM clean_condition c JOIN patient_key k USING (raw_id)
LEFT JOIN encounter_key e ON e.raw = c.raw_encounter
ORDER BY patient_id, start_date, code, encounter_id;

CREATE TABLE research.medication AS
SELECT
    k.patient_id, e.made_up AS encounter_id, y.made_up AS payer_id,
    m.start_date + k.shift_days AS start_date, m.stop_date + k.shift_days AS stop_date,
    m.code, m.product_name, array_to_string(m.ingredients, ' / ') AS generic_name, m.ingredients,
    m.dispenses, m.reason_code, m.reason_name, m.near_repeat,
    least(m.age_years, 90) AS age_years, m.after_death
FROM clean_medication m JOIN patient_key k USING (raw_id)
LEFT JOIN encounter_key e ON e.raw = m.raw_encounter
LEFT JOIN payer_key y ON y.raw = m.raw_payer
ORDER BY patient_id, start_date, code, encounter_id, stop_date;

CREATE TABLE research.observation AS
SELECT
    k.patient_id, e.made_up AS encounter_id,
    o.result_date + k.shift_days AS result_date,
    o.code, o.name, o.value_number, o.unit, o.value_text,
    least(o.age_years, 90) AS age_years, o.after_death
FROM clean_observation o JOIN patient_key k USING (raw_id)
LEFT JOIN encounter_key e ON e.raw = o.raw_encounter
ORDER BY patient_id, result_date, code, name, encounter_id, value_number, value_text;
