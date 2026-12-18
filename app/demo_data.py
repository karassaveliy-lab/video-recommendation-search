from app.embeddings import unit
from app.config import TAX

# Hand-authored fixture concepts. These are synthetic vectors for algorithm demonstration.
ROWS = [
 ("Ужин при свечах","food","review","romantic",.2,"couple",["restaurant","date","dinner"],"Тихий ресторан со столиками на двоих."),
 ("Кофейня у парка","food","vlog","calm",.3,"friends",["coffee","cafe"],"Кофе и десерты рядом с парком."),
 ("Пицца для компании","food","promo","joyful",.6,"group",["pizza","restaurant"],"Пиццерия с большим общим столом."),
 ("Прогулка по набережной","travel","vlog","romantic",.3,"couple",["date","walk"],"Вечерняя прогулка вдоль реки."),
 ("Поход в горы","travel","documentary","energetic",.8,"friends",["hiking","mountains"],"Маршрут по горной тропе."),
 ("Семейный музей","culture","review","calm",.2,"family",["museum","art"],"Экспозиция городской истории."),
 ("Выставка живописи","culture","review","romantic",.2,"couple",["art","gallery","date"],"Галерея с вечерними выставками."),
 ("Тренировка в парке","sport","tutorial","energetic",.9,"solo",["fitness","running"],"Разминка и бег на свежем воздухе."),
 ("Урок растяжки","sport","tutorial","calm",.3,"solo",["stretching","fitness"],"Спокойная последовательность упражнений."),
 ("Компьютер на Ryzen","technology","review","neutral",.5,"solo",["ryzen","computer","cpu"],"Обзор сборки компьютера с процессором Ryzen."),
 ("Настройка монитора","technology","tutorial","neutral",.4,"solo",["monitor","computer"],"Настройки рабочего монитора."),
 ("Урок фотографии","education","tutorial","calm",.4,"solo",["photography","camera"],"Основы композиции в фотографии."),
 ("Вечер настольных игр","entertainment","vlog","joyful",.7,"friends",["games","friends"],"Компания играет в настольные игры."),
 ("Уход за волосами","beauty","tutorial","calm",.3,"solo",["hair","care"],"Обзор средств ухода за волосами."),
 ("Книжный магазин","shopping","review","calm",.2,"solo",["books","store"],"Подборка книг в небольшом магазине."),
 ("Мастер-класс керамики","education","tutorial","joyful",.5,"couple",["ceramics","date"],"Работа с глиной на гончарном круге.")
]

def synthetic_vector(category, tags):
    v = [0.0]*768
    v[TAX["categories"].index(category)] = 1
    concepts = ["date","restaurant","computer","fitness","art","coffee","games","ryzen"]
    for i,concept in enumerate(concepts,20):
        if concept in tags:
            v[i] = .65
    return unit(v)

def demo_query_vector(query):
    import json
    from app.config import ROOT
    q = query.casefold().strip().rstrip("?")
    fixtures = json.loads((ROOT / "datasets/golden/search_synthetic.json").read_text(encoding="utf-8"))
    for item in fixtures:
        if item["query"].casefold().rstrip("?") == q:
            return synthetic_vector(item["category"],item["concepts"])
    return None

