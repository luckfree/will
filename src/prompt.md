
Write a python function to build an sqlite3 table of sample data. 

The table should have the following columns:
- id (primary key)
- Terpene profile (percentage between 0 and 4, to two decimal places)
- Product type (string taking one of the following values: flower, pre-roll, edible, concentrate, topical)
- Type of cannabis (string taking one of the following values: Sativa, Hybrid, Indica)
- Extraction method (string taking one of the following values: chemical, physical)
- THC  (float)
- CBD  (float)
- CBG (float)
- created_at (timestamp)
- updated_at (timestamp)
- product name (string, unique)
- product description (string)
- product image (string)
- product price (float)
- product category (string)
- product subcategory (string)
- product tags (string)
- product reviews (string)
- product rating (float)

The function should take a list of dictionaries, each dictionary containing the data for a single sample.  A separate function will be specced later to populate the dictionaries.

The function should return the name of the table created.

The function should be named build_cannabis_table and be placed in the src folder of the project.

The function should be called in the main.py file.


-----

prompt 2

Write a python function to build a dictionary that can be passed into build_cannabis_table() function.

The dictionary should have the following key values:
- id (primary key, uuid)
- terpene profile (float, between 0 and 4, to two decimal places, selected randomly from a uniform distribution)
- product type (string, selected randomly from one of the following values: 'flower', 'pre-roll', 'edible', 'concentrate', 'topical')
- type of cannabis (string, selected randomly from one of the following values: 'Sativa', 'Hybrid', 'Indica')
- extraction method (string, selected randomly from one of the following values: 'chemical', 'physical')
- THC  (float, between 0 and 4, to two decimal places, selected randomly from a uniform distribution)
- CBD  (float, between 0 and 4, to two decimal places, selected randomly from a uniform distribution)
- CBG (float, between 0 and 4, to two decimal places, selected randomly from a uniform distribution)
- created_at (timestamp)
- updated_at (timestamp)
- product name (string, unique, a random combination of three words the first be a synonym for size, the second a word for a color [e.g., 'blue', 'azure', 'amethyst'] and the third a word for a feeling )
- product description (string, use 'tbd' for all)
- product image (string, use 'tbd' for all)
- product price (float, between 5 and 40, to two decimal places, selected randomly from a uniform distribution)
- product category (string, use 'tbd' for all)
- product subcategory (string, use 'tbd' for all)
- product tags (string, use 'tbd' for all)
- product reviews (string, use 'tbd' for all)
- product rating (float, between 1 and 5, to one decimal places, selected randomly from a normal distribution with a mean of 3.2 and a standard deviation of .45)

---------

new prompt

Assume we have an sqlite3 database with poopulated tables for:
 products 
 users  
 reviews 
 stores
 store_inventory

we want a streamlit app with this functionality

1. slect a user from a dropdown (later, this will be sign in as a user)

2. select a product and leave a review

3. get a recomendation from all products

4. get a recomendation from a specific store inventory

   