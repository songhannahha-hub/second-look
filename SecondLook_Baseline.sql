-- Run with DuckDB from the SecondLook directory. No model or generator required.
-- In Python: import duckdb; duckdb.sql(open("SecondLook_Baseline.sql").read()).show()
-- Narrow baseline designed after reading the template generator. No blind test claim.
CREATE OR REPLACE TEMP VIEW decisions AS
WITH committed AS (
 SELECT hub, sku, sum(reserved) AS used
 FROM 'full/reservations.parquet' GROUP BY hub, sku
), capacity AS (
 SELECT v.style_id, v.size_code, s.hub,
        min((s.on_hand - s.qc_hold - coalesce(r.used,0)) // c.units) AS packs
 FROM 'full/stock.parquet' s
 LEFT JOIN committed r USING(hub, sku)
 JOIN 'full/variants.parquet' v USING(sku)
 JOIN 'full/components.parquet' c USING(sku)
 WHERE c.offer_id BETWEEN 20000 AND 25004
 GROUP BY v.style_id, v.size_code, s.hub
), parsed AS (
 SELECT case_id, split,
   try_cast(regexp_extract(message,'LB-([0-9]+)',1) AS INTEGER) AS style_id,
   regexp_extract(message,' (M|L|XL|XXL|3XL)[.,? ]',1) AS size_code,
   try_cast(regexp_extract(message,'([0-9]+) (mixed 3-packs|bộ 3 phối màu)',1) AS INTEGER) AS asked,
   try_cast(regexp_extract(message,'(Ưu tiên kho|Use hub) ([0-9]+)',2) AS INTEGER) AS first_hub,
   try_cast(regexp_extract(message,'(qua kho|remainder to hub) ([0-9]+)',2) AS INTEGER) AS second_hub
 FROM 'full/requests.csv'
)
SELECT p.case_id, p.split,
 CASE WHEN asked IS NULL OR a.packs IS NULL THEN 'clarify'
      WHEN asked <= a.packs THEN 'single'
      WHEN a.packs > 0 AND asked <= a.packs + b.packs THEN 'split'
      ELSE 'defer' END AS prediction
FROM parsed p
LEFT JOIN capacity a ON p.style_id=a.style_id AND p.size_code=a.size_code AND p.first_hub=a.hub
LEFT JOIN capacity b ON p.style_id=b.style_id AND p.size_code=b.size_code AND p.second_hub=b.hub;

-- Scoring only. The query above never reads the answer key.
SELECT split, count(*) AS cases, count(*) FILTER (WHERE prediction=decision) AS matches,
       count(*) FILTER (WHERE prediction IS DISTINCT FROM decision) AS errors
FROM decisions LEFT JOIN 'full/grader_only.csv' USING(case_id)
GROUP BY split ORDER BY split;
