import streamlit as st
import requests

st.title("Grocery Price AI Agent")
question = st.text_input("Ask Product")

if st.button("Search"):
    if not question.strip():
        st.warning("Enter a product name.")
    else:
        try:
            response = requests.get(
                "http://127.0.0.1:8000/ask",
                params={"query": question},
                timeout=60
            )
            response.raise_for_status()
            data = response.json()
            best = data.get("best")

            if best:
                st.subheader("Cheapest Product")
                if best.get("image_url"):
                    st.image(best["image_url"], width=160)
                st.write(f"Platform: {best['platform']}")
                st.write(f"Product: {best['product']}")
                st.write(f"Quantity: {best.get('quantity') or 'Not available'}")
                st.write(f"Price: Rs. {best['price']}")
                st.write(f"URL: {best['url']}")
            else:
                st.warning("No products found.")

            if data.get("errors"):
                st.warning("Some providers could not be checked.")
                st.json(data["errors"])

            st.subheader("All Products")
            products = data.get("all_products", [])
            if products:
                for index, product in enumerate(products, start=1):
                    image_col, detail_col = st.columns([1, 3])
                    with image_col:
                        if product.get("image_url"):
                            st.image(product["image_url"], width=120)
                        else:
                            st.write("No image")
                    with detail_col:
                        st.markdown(f"**{index}. {product.get('product', 'Product')}**")
                        st.write(f"Platform: {product.get('platform', 'Not available')}")
                        st.write(f"Quantity: {product.get('quantity') or 'Not available'}")
                        st.write(f"Price: Rs. {product.get('price', 'Not available')}")
                        st.markdown(f"[Open product/search page]({product.get('url', '#')})")
                    st.divider()
            else:
                st.write("No products to show.")
        except requests.RequestException as exc:
            st.error("Backend API Error")
            st.write(str(exc))