import re

# Initial demo vocabulary. Extend this mapping with the cleaned dataset vocabulary.
ALIASES = {
 'egg': ['鸡蛋', 'eggs'], 'tomato': ['番茄', '西红柿', 'tomatoes'],
 'tofu': ['豆腐'], 'chicken': ['鸡肉', '鸡胸肉', 'chicken breast'],
 'rice': ['米饭', '大米'], 'noodle': ['面条', 'noodles'],
 'broccoli': ['西兰花'], 'mushroom': ['蘑菇', 'mushrooms'],
 'onion': ['洋葱', 'onions'], 'garlic': ['大蒜', '蒜'],
 'chili': ['辣椒', '辣', 'chilli', 'chili pepper'], 'peanut': ['花生', 'peanuts'],
 'beef': ['牛肉'], 'pork': ['猪肉'], 'fish': ['鱼'], 'shrimp': ['虾'],
 'salt': ['盐'], 'water': ['水'], 'oil': ['油'], 'soy sauce': ['酱油'],
 'potato': ['土豆', 'potatoes'], 'spinach': ['菠菜'],
}
MEAT = {'chicken', 'beef', 'pork', 'fish', 'shrimp', 'bacon', 'ham', 'gelatin', 'chicken broth', 'fish sauce', 'oyster sauce'}



# Conservative dietary check: detect explicit animal ingredients in compound names.
# These checks do not certify unlisted ingredients or every ingredient family.
ANIMAL_PATTERN = re.compile(
    r'\b(chicken|beef|pork|bacon|ham|turkey|lamb|veal|venison|fish|salmon|tuna|'
    r'shrimp|prawn|prawns|anchovy|anchovies|gelatin|lard|oyster|oysters|clam|clams|'
    r'mussel|mussels|crab|lobster|scallop|scallops|duck|goose|pepperoni|prosciutto)\b'
)


def is_animal_ingredient(value):
    value = value.lower()
    if re.search(r'\b(vegetarian|vegan|meatless)\b', value):
        return False
    return bool(ANIMAL_PATTERN.search(value))

# Common UI/query translations; the catalog itself comes from every dataset ingredient.
ALIASES.update({
 'butter':['黄油'], 'sugar':['糖','白糖'], 'milk':['牛奶'], 'flour':['面粉'],
 'all-purpose flour':['中筋面粉'], 'bread flour':['高筋面粉'], 'cornstarch':['玉米淀粉'],
 'cheese':['奶酪','芝士'], 'cheddar cheese':['切达奶酪'], 'parmesan cheese':['帕尔马干酪'],
 'cream':['奶油'], 'heavy cream':['淡奶油'], 'yogurt':['酸奶'], 'honey':['蜂蜜'],
 'olive oil':['橄榄油'], 'vegetable oil':['植物油'], 'sesame oil':['香油','芝麻油'],
 'black pepper':['黑胡椒'], 'white pepper':['白胡椒'], 'pepper':['胡椒'],
 'vinegar':['醋'], 'rice vinegar':['米醋'], 'lemon':['柠檬','lemons'],
 'lemon juice':['柠檬汁'], 'lime juice':['青柠汁'], 'ginger':['姜','生姜'],
 'garlic cloves':['蒜瓣','garlic clove'], 'green onions':['葱','小葱','香葱','scallions','spring onions','green onion'],
 'shiitake mushroom':['香菇','shiitake mushrooms'], 'button mushroom':['口蘑','button mushrooms'],
 'carrot':['胡萝卜','carrots'], 'cabbage':['卷心菜','包菜'], 'chinese cabbage':['大白菜'],
 'cucumber':['黄瓜','cucumbers'], 'celery':['芹菜'], 'lettuce':['生菜'],
 'bell pepper':['彩椒','甜椒'], 'green pepper':['青椒'], 'red bell pepper':['红甜椒'],
 'eggplant':['茄子'], 'zucchini':['西葫芦'], 'pumpkin':['南瓜'], 'sweet potato':['红薯','sweet potatoes'],
 'corn':['玉米'], 'peas':['豌豆'], 'green beans':['四季豆'], 'asparagus':['芦笋'],
 'chicken breast':['鸡胸肉','chicken breasts'], 'chicken thighs':['鸡腿肉'],
 'ground beef':['牛肉末','绞牛肉'], 'ground pork':['猪肉末'], 'bacon':['培根'],
 'ham':['火腿'], 'sausage':['香肠','sausages'], 'lamb':['羊肉'], 'duck':['鸭肉'],
 'salmon':['三文鱼'], 'tuna':['金枪鱼'], 'crab':['螃蟹','蟹'], 'clam':['蛤蜊','clams'],
 'cooked rice':['米饭','熟米饭','熟饭'], 'pasta':['意面','意大利面'], 'spaghetti':['意大利细面'],
 'bread':['面包'], 'oats':['燕麦'], 'quinoa':['藜麦'], 'chickpeas':['鹰嘴豆','garbanzo beans'],
 'lentils':['扁豆'], 'black beans':['黑豆'], 'kidney beans':['红腰豆'],
 'apple':['苹果','apples'], 'banana':['香蕉','bananas'], 'orange':['橙子','oranges'],
 'strawberries':['草莓'], 'blueberries':['蓝莓'], 'avocado':['牛油果'],
 'walnuts':['核桃'], 'almonds':['杏仁'], 'sesame seeds':['芝麻'],
 'cumin':['孜然'], 'cinnamon':['肉桂'], 'paprika':['红椒粉'], 'chili powder':['辣椒粉'],
 'basil':['罗勒'], 'parsley':['欧芹'], 'cilantro':['香菜'], 'rosemary':['迷迭香'],
 'chicken broth':['鸡汤'], 'vegetable broth':['蔬菜汤'], 'tomato sauce':['番茄酱'],
 'coconut milk':['椰奶'], 'soy milk':['豆奶'], 'baking powder':['泡打粉'],
 'yeast':['酵母'], 'soy sauce':['酱油','生抽'], 'oyster sauce':['蚝油'],
})
# Do not equate cooked rice with raw rice or chicken breast with arbitrary chicken.
ALIASES['rice'] = ['大米','生米']
ALIASES['chicken'] = ['鸡肉']
_ALIAS_LOOKUP = {alias:canonical for canonical, aliases in ALIASES.items() for alias in [canonical,*aliases]}
DISPLAY_NAMES = {canonical: next((x for x in aliases if re.search(r'[\u4e00-\u9fff]',x)), canonical)
                 for canonical,aliases in ALIASES.items()}
_PATTERNS = [(canonical, tuple((alias, None if re.search(r'[\u4e00-\u9fff]',alias) else
              re.compile(r'(?<!\w)'+re.escape(alias)+r'(?!\w)')) for alias in [canonical,*aliases]))
             for canonical,aliases in ALIASES.items()]


def normalize(value):
    value = re.sub(r'\s+', ' ', value.strip().lower())
    return _ALIAS_LOOKUP.get(value,value)


def mentions(text):
    text=text.lower()
    return [canonical for canonical,patterns in _PATTERNS
            if any(alias in text if pattern is None else pattern.search(text) for alias,pattern in patterns)]


def tokens(text):
    # Document indexing uses English terms; expand Chinese mentions only for queries.
    # Avoid scanning the entire translation dictionary for every English recipe.
    terms=re.findall(r'[a-z0-9]+',text.lower())
    if re.search(r'[\u4e00-\u9fff]',text):
        for value in mentions(text):terms.extend(re.findall(r'[a-z0-9]+',value))
    return terms


FAMILIES = {
 'chicken':re.compile(r'\bchicken\b'), 'beef':re.compile(r'\bbeef\b'),
 'pork':re.compile(r'\bpork\b'), 'mushroom':re.compile(r'\bmushrooms?\b'),
 'tomato':re.compile(r'\btomato(?:es)?\b'), 'potato':re.compile(r'\bpotato(?:es)?\b'),
 'salmon':re.compile(r'\bsalmon\b'), 'shrimp':re.compile(r'\b(shrimp|shrimps|prawns?)\b'),
 'oats':re.compile(r'\boats\b'), 'rice':re.compile(r'\brice\b'),
 'chili':re.compile(r'\b(chili|chilli|cayenne|jalapeno|habanero)\b'),
 'peanut':re.compile(r'\bpeanuts?\b'),
}


def ingredient_matches(actual, requested, excluded=False):
    actual,requested=normalize(actual),normalize(requested)
    if actual==requested:return True
    pattern=FAMILIES.get(requested)
    if not pattern or not pattern.search(actual):return False
    if excluded:return True
    # Owning raw meat/produce does not imply owning stock, sauce or a prepared dish.
    if re.search(r'\b(broth|stock|soup|sauce|seasoning|flavor|cooked|canned|paste|juice|butter|flour|powder|oil|extract|cream|sausage|bouillon|dried|dehydrated|mix)\b',actual):return False
    return True


def matching_vocabulary(vocabulary, requested, excluded=False):
    requested={normalize(value) for value in requested}
    families=requested & FAMILIES.keys()
    return {ingredient for ingredient in vocabulary
            if ingredient in requested or any(ingredient_matches(ingredient,value,excluded) for value in families)}
