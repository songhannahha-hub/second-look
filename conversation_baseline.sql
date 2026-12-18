-- Transparent lexical baseline. Reads customer language only for quantities and permissions.
CREATE OR REPLACE TEMP VIEW extracted AS
WITH txt AS (
 SELECT case_id, lower(strip_accents(string_agg(t.text,' ' ORDER BY idx) FILTER(WHERE t.role='buyer'))) msg,
 lower(string_agg(t.text,' ' ORDER BY idx) FILTER(WHERE t.role='signed_po')) po
 FROM inputs, unnest(turns) WITH ORDINALITY x(t,idx) GROUP BY case_id
), fields AS (
 SELECT *, try_cast(nullif(regexp_extract_all(msg,'([0-9]+) *(bo|set|combo|pack)',1)[-1],'') AS INTEGER) num,
 regexp_matches(msg,'(2|hai) (dot|chuyen|drops)|chia may chuyen|partial delivery is fine|gui chuyen sau|con lai di sau|tach 2 lan') yes_split,
 regexp_matches(msg,'mot (luot|lan|chuyen)|1 (luot|lan|chuyen)|nhan dung 1|khong nhan le|gom giao|mot xe|giao chung|ship 1 phat') one_trip,
 coalesce(regexp_matches(po,'single delivery|one consignment|prohibited|no partial'),false) signed_one
 FROM txt
)
SELECT case_id,
 CASE WHEN regexp_matches(msg,'cong them 10 bo') THEN try_cast(regexp_extract(msg,'([0-9]+) bo',1) AS INTEGER)+10
 ELSE coalesce(num, CASE WHEN contains(msg,'6 chuc bo') THEN 60 WHEN contains(msg,'9 chuc bo') THEN 90 WHEN contains(msg,'7 chuc bo') THEN 70 END,
 try_cast(regexp_extract(po,'([0-9]+) (packs|sets)',1) AS INTEGER)) END AS packs,
 CASE WHEN regexp_matches(msg,'huy |bo ma nay') THEN 'cancel'
 WHEN regexp_matches(msg,'hoi de|xin gia|chua giu|khoan chot') THEN 'check'
 WHEN signed_one AND yes_split THEN 'conflict' ELSE 'ok' END AS gate,
 CASE WHEN regexp_matches(msg,'dung (hang |lo )?kho 1|kho so 1|chi lay dung kho') THEN 'primary'
 WHEN signed_one OR one_trip THEN 'one'
 WHEN yes_split OR coalesce(contains(po,'partial shipments allowed'),false) THEN 'many'
 ELSE 'unknown' END AS receipt
FROM fields;
