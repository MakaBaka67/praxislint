BASE = {'east': 250, 'west': 400}


def price(route, grams):
    if route not in BASE or not 1 <= grams <= 25000:
        raise ValueError('invalid destination or weight')
    extra = max(0, grams - 1000)
    units = extra // 500
    return BASE[route] + units * 35
