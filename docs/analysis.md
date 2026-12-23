# Financial analysis: methods and limits

Every figure below is a dbt model, tested on a fictional dataset whose answer is known
([tests/integration/test_marts.py](../tests/integration/test_marts.py)). The computations
that SQL expresses badly are plain Python functions in
[analysis/](../src/carrefour_receipts_api/analysis/).

"Complete" months only: the month of the last purchase is never compared with a whole one.

## Personal inflation — `mart_inflation`, `mart_price_index`

- **Same products only.** Each product is compared with itself, on its shelf price. Buying
  cheaper brands or more promotions is not deflation: those show up in the breakdown below.
- **Over 12 months** (`mart_inflation`): the last 12 months against the 12 before, each
  product weighing its share of the spend in both years (Törnqvist index).
- **Trend per quarter** (`mart_price_index`): a time-product regression over every product
  seen in at least two quarters. Chaining quarter after quarter was tried and dropped: with
  few common products it drifts upwards.
- **80% interval**, from resampling the products. A personal basket is a small sample.
- `basket_share` says how much of the food spend the comparison covers. Labels change on
  the till, so a real basket never reaches 100%.
- Price ratios beyond 2 are dropped: under one truncated label, that is another pack.
- INSEE's food index ([series 011813717](https://www.insee.fr/fr/statistiques/serie/011813717))
  is averaged over exactly the same months. `make refresh-cpi` updates it.

Validation: on data where every price rises by 4% a year, both indexes find 4% ± 0.5.

## Why the spending changed — `mart_spend_change`

The last 12 months against the 12 before, split into five effects that add up to the change
to the cent (dbt test): `price`, `quantity`, `assortment` (dearer or cheaper choices within
a subcategory), `discount`, and `other` (coupons and promo codes, not tied to an article).
The joint effect of price and quantity is shared equally between them (Bennet).

`price` needs the same product in both years; `price_coverage` gives that share. Outside it,
a price rise on a renamed product counts as `assortment`.

## Savings — `mart_monthly_overview`

The real discount rate adds three things of different natures, over the shelf price:

- `immediate_discount`: checkout discounts, coupons and promo codes, read on the receipts.
  `coupon_discount` is the part given by the "Coupon Rem Caisse" lines, which reduce the
  total without naming an article; `promotion_discount` is the rest, on the articles;
- `loyalty_burned`: cagnotte spent, read in the payments. What is *earned* is shown apart,
  because it is only a promise, and it is unknown for some months;
- `voucher_saving`: gift vouchers bought below their face value. The till cannot know, so
  the rate is yours to declare: `GIFT_VOUCHER_DISCOUNT_PERCENT` in `.env` (0 by default).
  It applies to every voucher of the history, in the month it was spent.

`total_paid` keeps the vouchers at face value, as on the receipt.

## Forecast — `mart_spend_forecast`

- **End of the month**: spent so far, plus the median of what past months still spent after
  the same day.
- **Next three months**: four simple methods (average of 3, 6 or 12 months, seasonal) are
  replayed on past months, and the one with the smallest error is kept. The seasonal one
  only competes from 24 complete months on.
- The 80% interval is made of those replayed errors, not of a theoretical formula.

"Current month" means the month of the last purchase loaded, not today's.

## Unusual months — `mart_unusual_months`

Distance from the median of the 12 months before, in robust standard deviations; flagged
beyond 3.5. The subcategory that moved the most is given as a lead, not as a proof.

## Not possible with this data

Comparing store and Drive prices for the same product: receipts carry no barcode, and the
two channels write labels differently.
