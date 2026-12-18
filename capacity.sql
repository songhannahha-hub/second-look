-- Replace @scale with mini or full after validating the choice.
CREATE OR REPLACE TEMP VIEW available AS
WITH r AS (SELECT hub,sku,sum(reserved) held FROM '@scale/reservations.parquet' GROUP BY ALL)
SELECT hub,sku, on_hand-qc_hold-coalesce(held,0) free_units
FROM '@scale/stock.parquet' LEFT JOIN r USING(hub,sku);

CREATE OR REPLACE TEMP VIEW limits_by_case AS
SELECT case_id,hub,min((free_units - CASE WHEN hub=2
 THEN additional_hold_each_color_hub2 ELSE 0 END)//units) AS capacity
FROM inputs i JOIN '@scale/variants.parquet' v
ON i.style='LB-'||lpad(v.style_id::VARCHAR,4,'0') AND i.size=v.size_code
JOIN '@scale/components.parquet' c USING(sku)
JOIN available USING(sku)
WHERE c.offer_id BETWEEN 20000 AND 25004 AND hub IN (1,2)
GROUP BY ALL;
