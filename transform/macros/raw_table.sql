{#-
  Read a dlt-loaded table with a fixed set of typed columns.

  dlt only creates what it has seen, so a personal extract can lack a whole table (no
  Drive order, no coupon) or a column (always NULL). Both come back here as typed NULLs
  or an empty relation instead of a build error.

  dlt also splits a column in two when a decimal shows up after integers: `amount` keeps
  the integers and `amount__v_double` gets the decimals. The loader prevents it now, but
  databases loaded before that fix still hold them, so both are merged back.
-#}
{% macro raw_table(table, columns) %}
{%- set src = source('raw', table) -%}
{%- set present = [] -%}
{%- if execute -%}
  {%- set relation = adapter.get_relation(src.database, src.schema, src.identifier) -%}
  {%- if relation is not none -%}
    {%- set present = adapter.get_columns_in_relation(relation) | map(attribute='name') | list -%}
  {%- endif -%}
{%- endif -%}
select
{%- for name, type in columns.items() %}
  {%- set parts = [] -%}
  {%- for column in present if column == name or column.startswith(name ~ '__v_') -%}
    {%- do parts.append('cast("' ~ column ~ '" as ' ~ type ~ ')') -%}
  {%- endfor %}
    {{ 'coalesce(' ~ parts | join(', ') ~ ', null)' if parts else 'cast(null as ' ~ type ~ ')' }} as "{{ name }}"
    {%- if not loop.last %},{% endif %}
{%- endfor %}
{% if present %}from {{ src }}{% else %}where false{% endif %}
{% endmacro %}
