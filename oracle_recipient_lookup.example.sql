SELECT
    buyer.nip AS buyer_nip,
    buyer.name AS buyer_name,
    buyer.street_prefix AS buyer_street_prefix,
    buyer.street_name AS buyer_street_name,
    buyer.building_number AS buyer_building_number,
    buyer.postal_code AS buyer_postal_code,
    buyer.city AS buyer_city,
    buyer.jst_code AS buyer_jst_code,
    buyer.gv_code AS buyer_gv_code,
    recipient.nip AS recipient_nip,
    recipient.internal_id AS recipient_internal_id,
    recipient.name AS recipient_name,
    recipient.street_prefix AS recipient_street_prefix,
    recipient.street_name AS recipient_street_name,
    recipient.building_number AS recipient_building_number,
    recipient.postal_code AS recipient_postal_code,
    recipient.city AS recipient_city,
    recipient.role_code AS recipient_role_code,
    invoice.issue_city AS issue_city,
    invoice.bank_account AS bank_account
FROM invoice_view invoice
LEFT JOIN buyer_view buyer
    ON buyer.customer_number = invoice.customer_number
LEFT JOIN recipient_view recipient
    ON recipient.customer_number = invoice.customer_number
WHERE invoice.customer_number = :customer_number
   OR buyer.nip = :buyer_nip
   OR recipient.name = :recipient_name
   OR invoice.invoice_number = :invoice_number
