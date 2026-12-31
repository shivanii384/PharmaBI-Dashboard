import io
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Table,
    TableStyle,
    Spacer,
    Image as PDFImage,
)

st.set_page_config(page_title="PharmaBI Dashboard", layout="wide")
st.title("PharmaBI Dashboard")
st.caption("Pharmacy sales, purchase, profit and inventory analysis")

# ---------------------------------------------------------
# File upload
# ---------------------------------------------------------
uploaded_file = st.file_uploader(
    "Upload a CSV or Excel file",
    type=["csv", "xlsx"],
)

if uploaded_file is None:
    st.info("Upload a CSV or Excel file to view the dashboard.")
    st.stop()

try:
    if uploaded_file.name.lower().endswith(".csv"):
        df = pd.read_csv(uploaded_file)
    else:
        df = pd.read_excel(uploaded_file)
except Exception as error:
    st.error(f"The file could not be read. Please check the file format. Details: {error}")
    st.stop()

if df.empty:
    st.warning("The uploaded file does not contain any records.")
    st.stop()

# ---------------------------------------------------------
# Recognize common column-name variations
# ---------------------------------------------------------
def normalize_name(value):
    return "".join(character.lower() for character in str(value) if character.isalnum())


column_aliases = {
    "Date": [
        "date", "salesdate", "transactiondate", "billdate", "orderdate"
    ],
    "Medicine_Name": [
        "medicine_name", "medicine", "medicinename", "product",
        "productname", "item", "itemname", "drugname"
    ],
    "Category": [
        "category", "medicinecategory", "productcategory", "itemcategory",
        "type"
    ],
    "Quantity_Sold": [
        "quantity_sold", "quantitysold", "qtysold", "soldquantity",
        "salesquantity", "units_sold"
    ],
    "Quantity_Purchased": [
        "quantity_purchased", "quantitypurchased", "qtypurchased",
        "purchasedquantity", "purchasequantity", "units_purchased"
    ],
    "Purchase_Price": [
        "purchase_price", "purchaseprice", "buyingprice", "costprice",
        "unitpurchaseprice"
    ],
    "Selling_Price": [
        "selling_price", "sellingprice", "saleprice", "salesprice",
        "unitprice", "retailprice"
    ],
    "Available_Stock": [
        "available_stock", "availablestock", "stock", "currentstock",
        "stockquantity", "quantityinstock"
    ],
    "Supplier": [
        "supplier", "suppliername", "vendor", "vendorname"
    ],
}

rename_map = {}
used_targets = set()

for original_column in df.columns:
    normalized_column = normalize_name(original_column)

    for standard_name, aliases in column_aliases.items():
        accepted_names = [normalize_name(standard_name)] + [
            normalize_name(alias) for alias in aliases
        ]

        if normalized_column in accepted_names and standard_name not in used_targets:
            rename_map[original_column] = standard_name
            used_targets.add(standard_name)
            break

df = df.rename(columns=rename_map)

# ---------------------------------------------------------
# Data cleaning
# ---------------------------------------------------------
uploaded_rows = len(df)
duplicate_rows = int(df.duplicated().sum())
df = df.drop_duplicates().copy()

numeric_columns = [
    "Quantity_Sold",
    "Quantity_Purchased",
    "Purchase_Price",
    "Selling_Price",
    "Available_Stock",
]

for column in numeric_columns:
    if column in df.columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")
        df.loc[df[column] < 0, column] = pd.NA

if "Date" in df.columns:
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")

clean_rows_before = len(df)

# Remove rows only when all available analysis fields are empty.
analysis_columns = [
    column for column in
    ["Date", "Medicine_Name", "Category"] + numeric_columns + ["Supplier"]
    if column in df.columns
]

if analysis_columns:
    df = df.dropna(how="all", subset=analysis_columns).copy()

invalid_rows = clean_rows_before - len(df)

if df.empty:
    st.error("No usable records were found in the uploaded file.")
    st.stop()

st.info(
    f"Uploaded records: {uploaded_rows} | "
    f"Duplicate records removed: {duplicate_rows} | "
    f"Empty records removed: {invalid_rows} | "
    f"Records available: {len(df)}"
)

# ---------------------------------------------------------
# Filters
# ---------------------------------------------------------
st.sidebar.header("Filters")

if "Date" in df.columns and df["Date"].notna().any():
    valid_dates = df["Date"].dropna()
    first_date = valid_dates.min().date()
    last_date = valid_dates.max().date()

    selected_dates = st.sidebar.date_input(
        "Date range",
        value=(first_date, last_date),
        min_value=first_date,
        max_value=last_date,
    )

    if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
        df = df[
            df["Date"].notna()
            & df["Date"].dt.date.between(selected_dates[0], selected_dates[1])
        ].copy()
else:
    st.sidebar.caption("Date filter is unavailable because no valid Date column was found.")

if "Category" in df.columns:
    categories = sorted(df["Category"].dropna().astype(str).unique().tolist())
    selected_categories = st.sidebar.multiselect("Category", categories)
    if selected_categories:
        df = df[df["Category"].astype(str).isin(selected_categories)].copy()
else:
    st.sidebar.caption("Category filter is unavailable.")

if "Medicine_Name" in df.columns:
    medicines = sorted(df["Medicine_Name"].dropna().astype(str).unique().tolist())
    selected_medicines = st.sidebar.multiselect("Medicine", medicines)
    if selected_medicines:
        df = df[df["Medicine_Name"].astype(str).isin(selected_medicines)].copy()
else:
    st.sidebar.caption("Medicine filter is unavailable.")

low_stock_level = st.sidebar.number_input(
    "Low stock level",
    min_value=0,
    max_value=1000000,
    value=30,
)

if df.empty:
    st.warning("No records match the selected filters.")
    st.stop()

# ---------------------------------------------------------
# Calculate only metrics supported by available columns
# ---------------------------------------------------------
sales_available = all(
    column in df.columns for column in ["Quantity_Sold", "Selling_Price"]
)
purchase_available = all(
    column in df.columns for column in ["Quantity_Purchased", "Purchase_Price"]
)
profit_available = all(
    column in df.columns
    for column in ["Quantity_Sold", "Selling_Price", "Purchase_Price"]
)

if sales_available:
    df["Sales"] = df["Quantity_Sold"] * df["Selling_Price"]

if purchase_available:
    df["Purchase"] = df["Quantity_Purchased"] * df["Purchase_Price"]

if profit_available:
    df["Profit"] = (
        df["Selling_Price"] - df["Purchase_Price"]
    ) * df["Quantity_Sold"]

sales = df["Sales"].sum() if sales_available else None
purchase = df["Purchase"].sum() if purchase_available else None
profit = df["Profit"].sum() if profit_available else None

if sales_available and profit_available and sales:
    margin = profit / sales * 100
else:
    margin = None

def format_currency(value):
    return f"Rs. {value:,.2f}" if value is not None else "Not Available"

def format_percentage(value):
    return f"{value:.2f}%" if value is not None else "Not Available"

kpis = [
    ("Total Sales", format_currency(sales)),
    ("Total Purchase", format_currency(purchase)),
    ("Gross Profit", format_currency(profit)),
    ("Profit Margin", format_percentage(margin)),
]

st.subheader("Business Overview")
kpi_columns = st.columns(4)
for column, (metric_name, metric_value) in zip(kpi_columns, kpis):
    column.metric(metric_name, metric_value)

# ---------------------------------------------------------
# Sales analysis
# ---------------------------------------------------------
st.subheader("Sales Analysis")

if sales_available and "Date" in df.columns and df["Date"].notna().any():
    month_sales = (
        df.dropna(subset=["Date"])
        .groupby(df.dropna(subset=["Date"])["Date"].dt.strftime("%Y-%m"))["Sales"]
        .sum()
    )
    st.write("Month-wise Sales")
    st.line_chart(month_sales)
else:
    st.info("Month-wise sales chart is unavailable. Valid Date, Quantity Sold and Selling Price columns are required.")

if sales_available and "Category" in df.columns:
    category_sales = df.groupby("Category", dropna=True)["Sales"].sum()
    if not category_sales.empty:
        st.write("Category-wise Sales")
        st.bar_chart(category_sales)
    else:
        st.info("Category-wise sales data is unavailable.")
else:
    st.info("Category-wise sales chart is unavailable. Category, Quantity Sold and Selling Price columns are required.")

# ---------------------------------------------------------
# Product performance
# ---------------------------------------------------------
st.subheader("Product Performance")

product = pd.DataFrame()

if "Medicine_Name" in df.columns:
    product_metrics = [
        column for column in ["Quantity_Sold", "Sales", "Profit"]
        if column in df.columns
    ]

    if product_metrics:
        product = df.groupby("Medicine_Name", dropna=True)[product_metrics].sum()
        if "Quantity_Sold" in product.columns:
            product = product.sort_values("Quantity_Sold", ascending=False)
        st.dataframe(product, use_container_width=True)
    else:
        st.info("Medicine names are available, but no product performance calculation can be made from the supplied columns.")
else:
    st.info("Product performance is unavailable because no recognizable Medicine Name column was found.")

# ---------------------------------------------------------
# Supplier analysis
# ---------------------------------------------------------
st.subheader("Supplier Analysis")

if "Supplier" in df.columns and "Purchase" in df.columns:
    supplier_purchase = df.groupby("Supplier", dropna=True)["Purchase"].sum()
    if not supplier_purchase.empty:
        st.bar_chart(supplier_purchase)
    else:
        st.info("No supplier purchase records are available.")
else:
    st.info("Supplier-wise purchase analysis is unavailable. Supplier, Quantity Purchased and Purchase Price columns are required.")

# ---------------------------------------------------------
# Stock analysis
# ---------------------------------------------------------
st.subheader("Inventory and Low Stock")

stock = pd.Series(dtype="float64")

if all(column in df.columns for column in ["Medicine_Name", "Available_Stock"]):
    stock_source = df.dropna(subset=["Medicine_Name", "Available_Stock"]).copy()

    if "Date" in stock_source.columns and stock_source["Date"].notna().any():
        stock_source = stock_source.sort_values("Date")

    if not stock_source.empty:
        latest_stock = stock_source.groupby("Medicine_Name")["Available_Stock"].last()
        stock = latest_stock[latest_stock <= low_stock_level]

        if not stock.empty:
            st.dataframe(
                stock.rename("Available Stock").to_frame(),
                use_container_width=True,
            )
        else:
            st.success("No low stock items were found at the selected threshold.")
    else:
        st.info("No valid stock records are available.")
else:
    st.info("Low stock analysis is unavailable. Medicine Name and Available Stock columns are required.")

# ---------------------------------------------------------
# PDF report
# ---------------------------------------------------------
def make_pdf():
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=35,
        leftMargin=35,
        topMargin=35,
        bottomMargin=35,
    )

    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("PharmaBI Dashboard Report", styles["Title"]))
    story.append(Spacer(1, 10))

    if "Date" in df.columns and df["Date"].notna().any():
        period_text = (
            f"Reporting Period: {df['Date'].min():%d-%m-%Y} "
            f"to {df['Date'].max():%d-%m-%Y}"
        )
    else:
        period_text = "Reporting Period: Not Available"

    story.append(Paragraph(period_text, styles["Normal"]))
    story.append(Spacer(1, 15))

    story.append(Paragraph("Business Summary", styles["Heading2"]))
    summary_rows = [["Metric", "Value"]] + [
        [name, value] for name, value in kpis
    ]
    story.append(Table(
        summary_rows,
        style=TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("PADDING", (0, 0), (-1, -1), 8),
        ]),
    ))
    story.append(Spacer(1, 15))

    def add_chart(title, series, chart_type="line", y_label="Value"):
        story.append(Paragraph(title, styles["Heading2"]))

        figure, axis = plt.subplots(figsize=(7, 3))
        if chart_type == "bar":
            series.plot(kind="bar", ax=axis)
        else:
            series.plot(ax=axis, marker="o")

        axis.set_ylabel(y_label)
        axis.grid(True, alpha=0.25)
        figure.tight_layout()

        image_buffer = io.BytesIO()
        figure.savefig(image_buffer, format="png", dpi=140)
        plt.close(figure)
        image_buffer.seek(0)

        story.append(PDFImage(image_buffer, width=480, height=205))
        story.append(Spacer(1, 12))

    if sales_available and "Date" in df.columns and df["Date"].notna().any():
        dated_data = df.dropna(subset=["Date"]).copy()
        month_sales_pdf = dated_data.groupby(
            dated_data["Date"].dt.strftime("%Y-%m")
        )["Sales"].sum()
        if not month_sales_pdf.empty:
            add_chart("Month-wise Sales", month_sales_pdf, "line", "Sales (Rs.)")
    else:
        story.append(Paragraph(
            "Month-wise Sales: Not Available",
            styles["Normal"],
        ))

    if sales_available and "Category" in df.columns:
        category_sales_pdf = df.groupby("Category", dropna=True)["Sales"].sum()
        if not category_sales_pdf.empty:
            add_chart(
                "Category-wise Sales",
                category_sales_pdf,
                "bar",
                "Sales (Rs.)",
            )
    else:
        story.append(Paragraph(
            "Category-wise Sales: Not Available",
            styles["Normal"],
        ))

    story.append(Paragraph("Product Performance", styles["Heading2"]))

    if not product.empty:
        product_rows = [["Medicine"] + [
            column.replace("_", " ") for column in product.columns
        ]]

        for medicine_name, row in product.iterrows():
            product_rows.append(
                [str(medicine_name)] + [
                    f"{value:,.2f}" if pd.notna(value) else "Not Available"
                    for value in row.tolist()
                ]
            )

        story.append(Table(
            product_rows,
            repeatRows=1,
            style=TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]),
        ))
    else:
        story.append(Paragraph(
            "Product performance data is not available.",
            styles["Normal"],
        ))

    story.append(Spacer(1, 12))
    story.append(Paragraph("Supplier-wise Purchase", styles["Heading2"]))

    if "Supplier" in df.columns and "Purchase" in df.columns:
        supplier_pdf = df.groupby("Supplier", dropna=True)["Purchase"].sum()
        supplier_rows = [["Supplier", "Purchase (Rs.)"]]
        supplier_rows += [
            [str(name), f"{value:,.2f}"]
            for name, value in supplier_pdf.items()
        ]
        if len(supplier_rows) > 1:
            story.append(Table(
                supplier_rows,
                repeatRows=1,
                style=TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]),
            ))
        else:
            story.append(Paragraph("No supplier records are available.", styles["Normal"]))
    else:
        story.append(Paragraph(
            "Supplier-wise purchase data is not available.",
            styles["Normal"],
        ))

    story.append(Spacer(1, 12))
    story.append(Paragraph("Low Stock Report", styles["Heading2"]))

    if all(column in df.columns for column in ["Medicine_Name", "Available_Stock"]):
        stock_rows = [["Medicine Name", "Available Stock"]]
        if not stock.empty:
            stock_rows += [
                [str(name), f"{value:,.2f}"]
                for name, value in stock.items()
            ]
        else:
            stock_rows.append(["No low stock items", "-"])
    else:
        stock_rows = [
            ["Medicine Name", "Available Stock"],
            ["Not Available", "Required columns missing"],
        ]

    story.append(Table(
        stock_rows,
        repeatRows=1,
        style=TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]),
    ))

    document.build(story)
    return buffer.getvalue()


st.divider()
st.download_button(
    label="Download PDF Report",
    data=make_pdf(),
    file_name="PharmaBI_Report.pdf",
    mime="application/pdf",
)
