"""Browsing taxonomy only; it never changes recipe facts or dietary constraints."""
import re

CATEGORIES = [
    ('meat', 'Meat'), ('seafood', 'Seafood'), ('vegetables', 'Vegetables'),
    ('eggs-dairy', 'Eggs & dairy'), ('noodles', 'Noodles & pasta'),
    ('grains', 'Rice & grains'), ('beans', 'Beans & tofu'), ('other', 'More'),
]
PREFERRED = {
    'meat':['chicken','chicken breast','chicken thighs','beef','ground beef','pork','ground pork','bacon','ham','sausage','lamb','turkey','duck'],
    'seafood':['salmon','shrimp','fish','tuna','cod','tilapia','crab','scallops','clam','mussels'],
    'vegetables':['tomato','onion','carrot','potato','broccoli','spinach','mushroom','bell pepper','zucchini','eggplant','cabbage','celery','cucumber','lettuce'],
    'eggs-dairy':['egg','egg whites','milk','cheddar cheese','parmesan cheese','mozzarella cheese','butter','heavy cream','yogurt','sour cream','cream cheese','feta cheese'],
    'noodles':['pasta','spaghetti','noodle','egg noodles','rice noodles','macaroni','linguine','fettuccine','penne pasta'],
    'grains':['rice','cooked rice','brown rice','long grain rice','basmati rice','jasmine rice','oats','rolled oats','quinoa','couscous','barley','bulgur'],
    'beans':['tofu','firm tofu','black beans','kidney beans','lentils','chickpeas','white beans','edamame'],
    'other':['apple','banana','avocado','strawberries','blueberries','lemon','orange','bread','flour','all-purpose flour','sugar','peanut','walnuts','almonds'],
}
EXACT = {ingredient:category for category,items in PREFERRED.items() for ingredient in items}
PATTERNS = [
    ('noodles',r'\b(noodles?|pasta|spaghetti|macaroni|linguine|fettuccine|penne|vermicelli|lasagna|ramen|udon)\b'),
    ('vegetables',r'\b(mushrooms?|tomato(?:es)?|onions?|carrots?|potato(?:es)?|broccoli|spinach|cabbage|celery|lettuce|zucchini|eggplant|cucumbers?|asparagus|bell pepper|cauliflower|leeks?|beets?|kale|artichokes?)\b'),
    ('seafood',r'\b(salmon|shrimp|prawns?|fish|tuna|cod|tilapia|crab|lobster|clams?|oysters?|mussels|scallops?|sardines?|anchov(?:y|ies)|trout|halibut|haddock|squid|calamari)\b'),
    ('meat',r'\b(chicken|beef|pork|bacon|ham|lamb|turkey|duck|veal|venison|sausage|pepperoni|prosciutto)\b'),
    ('beans',r'\b(tofu|beans?|lentils?|chickpeas?|edamame|tempeh)\b'),
    ('grains',r'\b(rice|oats|oatmeal|quinoa|couscous|barley|bulgur|millet|farro)\b'),
    ('eggs-dairy',r'\b(eggs?|milk|cheese|butter|cream|yogurt|yoghurt|mozzarella|cheddar|ricotta|parmesan|feta)\b'),
]
PATTERNS = [(key,re.compile(pattern)) for key,pattern in PATTERNS]


def categorize(ingredient):
    text=ingredient.lower()
    if text in EXACT:return EXACT[text]
    # Prepared products stay searchable, but don't crowd basic food categories.
    if re.search(r'\b(soup|broth|stock|sauce|mix|dressing|seasoning|flour|powder|extract)\b',text):return 'other'
    if re.search(r'\b(almond|soy|coconut|oat|peanut)\s+(milk|butter|cream)\b',text):return 'other'
    for category,pattern in PATTERNS:
        if pattern.search(text):return category
    return 'other'
