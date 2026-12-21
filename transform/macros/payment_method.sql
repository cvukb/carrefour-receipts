{#-
  Normalized payment method, shared by receipts (French labels) and Drive orders (codes).
  Refunds come first: a return is labelled `payment.type.label.returned` whatever the
  method it is paid back on.
-#}
{% macro payment_method(choice) %}
    case
        when lower({{ choice }}) like '%returned%'                      then 'refund'
        when lower({{ choice }}) like '%cagnotte%'
          or lower({{ choice }}) like '%fidelit%'
          or lower({{ choice }}) = 'eloyalty'                           then 'loyalty_wallet'
        when lower({{ choice }}) in ('carte pass', 'cbpass')            then 'pass_card'
        when lower({{ choice }}) in ('carte bancaire', 'cb')            then 'bank_card'
        when lower({{ choice }}) like '%bons d_achat%'                  then 'gift_voucher'
        when lower({{ choice }}) like '%bons de r_duction%'             then 'discount_voucher'
        when lower({{ choice }}) like '%titre restaurant%'              then 'meal_voucher'
        when lower({{ choice }}) like 'esp_ces'                         then 'cash'
        when lower({{ choice }}) = 'carrefour_epay'                     then 'carrefour_epay'
        else 'other'
    end
{% endmacro %}
