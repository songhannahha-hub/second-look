-- Reuse with any validated extraction adapter. This is the offline recommendation policy only.
CREATE OR REPLACE TEMP VIEW predicted AS
WITH caps AS (SELECT case_id,max(capacity) FILTER (hub=1) a,max(capacity) FILTER (hub=2) b FROM limits_by_case GROUP BY case_id)
SELECT e.*,a,b, CASE
 WHEN gate='cancel' THEN 'cancel' WHEN gate='check' THEN 'quote'
 WHEN gate='conflict' THEN 'review_po' WHEN gate='unit' OR packs IS NULL THEN 'ask_unit'
 WHEN packs<=a THEN 'primary'
 WHEN packs>a+b OR receipt='primary' THEN 'defer'
 WHEN receipt='many' THEN 'two_drops'
 WHEN transfer='confirmed' THEN 'consolidate'
 WHEN transfer='pending' THEN 'verify_transfer'
 WHEN receipt='one' THEN 'defer' ELSE 'ask_delivery' END decision
FROM extracted e JOIN caps USING(case_id) JOIN inputs USING(case_id);
