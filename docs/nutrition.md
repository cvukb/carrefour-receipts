# Nutrition: methods, sources and conventions

What the groceries bring, against two sets of benchmarks. **Purchases, not intake**: other
shops, restaurants, canteens, guests and leftovers are out of sight. The benchmarks are for
a healthy adult; nothing here is medical advice.

## From a label to servings

| Step | Where |
|---|---|
| label → subcategory → food | [seed_foods.csv](../transform/seeds/seed_foods.csv), `FoodFinder` in [categorization.py](../src/carrefour_receipts_api/categorization.py) |
| food → edible grams, nutrients, servings | `int_food_content` (one row per line) |
| totals per month, channel and food | `mart_nutrition` |
| servings against each benchmark | `mart_food_servings`, `dim_nutrition_targets` |

**Weights.** Receipts rarely give them all, so `weight_source` keeps track:

1. `measured`: the scale, or the size in the label (`500G`, `6X1.5L`), less what is not
   eaten (peel, bones, brine);
2. `piece`: a count times the usual weight of one (an egg, a kiwi, a baguette);
3. `price`: the amount paid, at the average price per kilogram of the same food in your own
   purchases, or of its subcategory if it was never weighed;
4. `unknown`: nothing. The line counts for zero, its share of spending is shown, and the
   totals it is missing from are marked `≥`.

**Rates.** By default the page relates everything to **2,000 kcal bought**, one day of an
average adult: this compares the make-up of the basket and needs no assumption about the
household. The other view divides by the days covered and by `HOUSEHOLD_SIZE` (`.env`), and
warns when the result is implausible. Alcohol is left out of the energy and nutrients.

A month is a poor unit (one 5 kg bag of rice lasts a season): the trend uses rolling
quarters.

## Benchmarks

Each one carries its source in
[seed_nutrition_targets.csv](../transform/seeds/seed_nutrition_targets.csv), shown at the
bottom of the page.

- **Daily Dozen** (Michael Greger, *How Not to Die*;
  [NutritionFacts.org](https://nutritionfacts.org/daily-dozen/)): one plant-based approach
  among others, not an official recommendation. Serving sizes are the metric ones of its
  [open-source app](https://github.com/nutritionfactsorg/daily-dozen-android). Spices,
  drinks and exercise cannot be read on a receipt and are listed as such. The project only
  states facts and links to the topic pages; no text is copied.
- **PNNS** (Santé publique France,
  [mangerbouger.fr](https://www.mangerbouger.fr/l-essentiel/les-recommandations-sur-l-alimentation-l-activite-physique-et-la-sedentarite)):
  the official French guidelines. Where they give no weight (nuts, legumes, whole grains),
  the Daily Dozen serving is used and the remark says so.
- **Saturated fat and sugars**: European reference intakes
  ([Regulation 1169/2011, annex XIII](https://www.legislation.gov.uk/eur/2011/1169/annex/XIII)).
  Sugars are *total* sugars, those of fruit and milk included.

## Sources of the weights and nutrients

- **Nutrients**: Anses, 2025. *Table de composition nutritionnelle des aliments Ciqual*,
  [doi:10.57745/RDMHWY](https://doi.org/10.57745/RDMHWY), Licence Ouverte. Only the rows in
  use are kept; `make refresh-ciqual` extracts them again. "Traces" and "< x" count as 0.
  One average value per kind of food, not the brand's.
- **Weight of a piece, inedible share**: USDA National Nutrient Database, Standard Reference 28.

## Conventions

No source settles these; they are choices, all in `seed_foods.csv`:

- **Sizes**: baguette 250 g; a bottle without a size holds 75 cl (wine, cider) or 70 cl
  (spirits); a jar of peeled chestnuts holds 0.58 g/ml.
- **Inedible share** when USDA has none: 15% for other fruit; gherkins are 55% drained weight.
- **Cooked per dry**, from the energy of both forms in Ciqual: lentils 2.6, other pulses 2.4,
  bulgur and quinoa 2.6, whole pasta 2.0, brown rice 1.9; instant noodles 3.3, from their
  water content. Syrups are diluted 8 times.
- **Stand-ins**: Ciqual has no liquid seasoning (Maggi, Viandox): fish sauce is used, the
  closest for salt. Powdered milk counts ten times its weight as dairy.
- **Fruit** is always counted by weight (150 g), so a small fruit is less than a serving.
- **Counted**: compotes and canned vegetables as fruit and vegetables (PNNS); sweetcorn as a
  vegetable for the Daily Dozen only; breaded fish as fish, at the weight sold; diet drinks
  and juices as sugary drinks (PNNS), 200 ml a glass.
- **Not counted**: soups, garlic, potatoes, yam and jams as vegetables or fruit; shellfish,
  prawns and surimi as fish; breaded poultry as processed meat (it does count as elaborate).
- **Degree of processing** (`raw`, `ingredient`, `simple`, `elaborate`) judges the kind of
  food, not the recipe: it is not a NOVA score, which needs the ingredient list.

## Check it

[test_nutrition.py](../tests/integration/test_nutrition.py) runs three baskets worked out by
hand through the real pipeline. To see what a label became:

```sql
select product_label, food, weight_source, edible_grams, energy_kcal
from int_food_content where product_label ilike '%lentil%';
```

To fix a match, add a keyword to the food in `seed_foods.csv` (or a row, then
`make refresh-ciqual`) and run `make dbt`.
