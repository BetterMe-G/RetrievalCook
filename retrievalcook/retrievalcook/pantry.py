"""Explicit basic seasoning list, separate from main ingredients and dietary checks."""
BASIC_SEASONINGS = frozenset({
    'water', 'salt', 'table salt', 'sea salt', 'fine sea salt', 'kosher salt',
    'coarse salt', 'coarse sea salt', 'fine salt', 'seasoning salt', 'seasoned salt',
    'salt and pepper', 'salt & freshly ground black pepper', 'salt & pepper',
    'pepper', 'black pepper', 'white pepper', 'ground black pepper',
    'fresh ground black pepper', 'freshly ground black pepper', 'ground white pepper',
    'oil', 'vegetable oil', 'cooking oil', 'olive oil', 'extra virgin olive oil',
    'canola oil', 'sunflower oil', 'soy sauce', 'light soy sauce', 'dark soy sauce',
    'low sodium soy sauce', 'low-sodium soy sauce', 'vinegar', 'white vinegar',
    'rice vinegar', 'apple cider vinegar', 'balsamic vinegar',
    'cumin', 'ground cumin', 'cinnamon', 'ground cinnamon', 'paprika',
    'smoked paprika', 'chili powder', 'cayenne pepper', 'red pepper flakes',
    'crushed red pepper flakes', 'dried oregano', 'dried basil', 'dried thyme',
    'garlic powder', 'onion powder', 'nutmeg', 'ground nutmeg', 'bay leaf', 'bay leaves',
})


def is_basic_seasoning(value):
    return value.strip().lower() in BASIC_SEASONINGS
