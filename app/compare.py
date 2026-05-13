def get_best_price(products):
    if not products:
        return None
    return min(
        products,
        key=lambda x: float(x["price"])
    )
