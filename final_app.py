# Actual Working Code

import pandas as pd
from shiny import App, ui, render, reactive
from shinywidgets import output_widget, render_widget
import plotly.express as px

# --- Data Loading and Prep ---
def load_data():
    # Attempt to read with different encodings if needed, but default to standard or 'latin1' given the symbols seen
    try:
        df = pd.read_csv('Final_Data.csv', encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv('Final_Data.csv', encoding='cp1252')
    
    # Ensure Score columns are numeric
    df['Extracted Score'] = pd.to_numeric(df['Extracted Score'], errors='coerce')
    
    # Clean Column Names standardizing
    # Using column indices based on user spec
    # 2: Gender, 3: Cleaned School, 4: Cleaned Region, 5: Cleaned City/Province
    
    # Create Mapping for Sections
    # English: 8:88
    # Science: 88:118
    # Math: 118:158
    # Logical Reasoning: 158:-1 (or to end)
    
    return df

df_full = load_data()

# Helper to get unique values for filters, sorted
def get_choices(col):
    vals = df_full[col].unique().astype(str)
    return sorted([v for v in vals if v != 'nan'])

# Column identifiers
COL_GENDER = df_full.columns[2]
COL_SCHOOL = df_full.columns[3]
COL_REGION = df_full.columns[4]
COL_CITY = df_full.columns[5]
COL_EXTRACTED_SCORE = 'Extracted Score'

# Section Index Ranges
IDX_ENGLISH = (8, 88)
IDX_SCIENCE = (88, 118)
IDX_MATH = (118, 158)
IDX_LOGIC = (158, df_full.shape[1]) # -1 logic usually means till last, assume implies rest

# --- UI Definition ---

# Shared Sidebar Content
def filter_sidebar(id_suffix=""):
    return ui.sidebar(
        ui.input_select(
            f"group_by_{id_suffix}", 
            "Analyze By", 
            choices={
                "None": "None",
                COL_GENDER: "Cleaned Gender",
                COL_SCHOOL: "Cleaned School",
                COL_REGION: "Cleaned Region",
                COL_CITY: "Cleaned City/Province"
            }
        ),
        ui.input_selectize(f"region_{id_suffix}", "Region", get_choices(COL_REGION), multiple=True),
        ui.input_selectize(f"city_{id_suffix}", "City", get_choices(COL_CITY), multiple=True),
        ui.input_selectize(f"school_{id_suffix}", "School", get_choices(COL_SCHOOL), multiple=True),
        title="Analysis Settings"
    )

app_ui = ui.page_navbar(
    # Tab 1: Pre-Test Results
    ui.nav_panel(
        "Pre-Test Results",
        ui.layout_sidebar(
            filter_sidebar("pre"),
            ui.navset_card_pill(
                    ui.nav_panel(
                    "Overall",
                    ui.card(output_widget("plot_overall_box", height="600px"), full_screen=True),
                    ui.card(output_widget("plot_overall_bar", height="600px"), full_screen=True)
                ),
                ui.nav_panel(
                    "English",
                    ui.input_select("q_english", "Select Question", choices=[]),
                    ui.card(output_widget("plot_english", height="600px"), full_screen=True)
                ),
                ui.nav_panel(
                    "Math",
                    ui.input_select("q_math", "Select Question", choices=[]),
                    ui.card(output_widget("plot_math", height="600px"), full_screen=True)
                ),
                ui.nav_panel(
                    "Science",
                    ui.input_select("q_science", "Select Question", choices=[]),
                    ui.card(output_widget("plot_science", height="600px"), full_screen=True)
                ),
                ui.nav_panel(
                    "Logical Reasoning",
                    ui.input_select("q_logic", "Select Question", choices=[]),
                    ui.card(output_widget("plot_logic", height="600px"), full_screen=True)
                ),
            )
        )
    ),
    
    # Tab 2: Post-Test Results
    ui.nav_panel(
        "Post-Test Results",
        ui.layout_sidebar(
            filter_sidebar("post"), # Placeholder specific ID
            ui.p("Post-Test Results Content Placeholder")
        )
    ),
    
    # Tab 3: Pre-Test & Post-Test Comparison
    ui.nav_panel(
        "Pre-Test & Post-Test Comparison",
        ui.layout_sidebar(
            filter_sidebar("comp"), # Placeholder specific ID
            ui.p("Comparison Analysis Placeholder")
        )
    ),
    
    # Tab 4: About the Program
    ui.nav_panel(
        "About the Program",
        ui.card(
            ui.h2("About the Program"),
            ui.p("This dashboard visualizes the results of the SIDLAK program assessments.")
        )
    ),
    
    title="SIDLAK Dashboard",
    id="main_nav"
)

# --- Server Logic ---

def server(input, output, session):
    
    # --- 0. Initialize Question Dropdowns ---
    # We populate these on start based on columns
    
    def get_cols_in_range(start, end):
        # Return list of (column_name, truncated_label) or similar
        # Using full questions might be too long, keeping them as is for now or truncating
        cols = df_full.columns[start:end]
        return {col: f"Q{i+1}: {col[:50]}..." for i, col in enumerate(cols)}

    @reactive.effect
    def _update_dropdowns():
        ui.update_select("q_english", choices=get_cols_in_range(*IDX_ENGLISH))
        ui.update_select("q_math", choices=get_cols_in_range(*IDX_MATH))
        ui.update_select("q_science", choices=get_cols_in_range(*IDX_SCIENCE))
        ui.update_select("q_logic", choices=get_cols_in_range(*IDX_LOGIC))

    # --- 0.5. Hierarchical Filter Logic ---
    @reactive.effect
    def _update_city_choices():
        regions = input.region_pre()
        if not regions:
            # If no region selected, show all possible cities
            choices = get_choices(COL_CITY)
        else:
            # Filter cities belonging to selected regions
            subset = df_full[df_full[COL_REGION].isin(regions)]
            vals = subset[COL_CITY].unique().astype(str)
            choices = sorted([v for v in vals if v != 'nan'])
        
        ui.update_selectize("city_pre", choices=choices)

    @reactive.effect
    def _update_school_choices():
        regions = input.region_pre()
        cities = input.city_pre()
        
        subset = df_full.copy()
        if regions:
            subset = subset[subset[COL_REGION].isin(regions)]
        if cities:
            subset = subset[subset[COL_CITY].isin(cities)]
            
        vals = subset[COL_SCHOOL].unique().astype(str)
        choices = sorted([v for v in vals if v != 'nan'])
        
        ui.update_selectize("school_pre", choices=choices)

    # --- 1. Reactive Data Filter (Shared Logic could be extracted) ---
    # Since prompt mostly focuses on Pre-Test for now, we implement logic for 'pre' inputs
    
    @reactive.calc
    def filtered_df_pre():
        out = df_full.copy()
        
        if input.region_pre():
            out = out[out[COL_REGION].isin(input.region_pre())]
            
        if input.city_pre():
            out = out[out[COL_CITY].isin(input.city_pre())]
            
        if input.school_pre():
            out = out[out[COL_SCHOOL].isin(input.school_pre())]
            
        return out

    # --- 2. Overall Tab Plots ---
    
    @render_widget
    def plot_overall_box():
        df = filtered_df_pre()
        if df.empty:
            return None
            
        group_col = input.group_by_pre()
        
        if group_col != "None":
            fig = px.box(
                df, 
                x=group_col, 
                y=COL_EXTRACTED_SCORE, 
                color=group_col,
                title=f"Score Distribution by {group_col}"
            )
        else:
            fig = px.box(
                df, 
                y=COL_EXTRACTED_SCORE, 
                title="Distribution of Extracted Scores"
            )
        
        fig.update_layout(template="plotly_white")
        return fig

    @render_widget
    def plot_overall_bar():
        df = filtered_df_pre()
        if df.empty:
            return None
        
        group_col = input.group_by_pre()
        
        if group_col != "None":
            # Bubble Plot: x=Score, y=Filter, size=Count
            df = df.dropna(subset=[COL_EXTRACTED_SCORE, group_col])
            if df.empty: return None

            counts = df.groupby([COL_EXTRACTED_SCORE, group_col]).size().reset_index(name='Count')
            
            fig = px.scatter(
                counts, 
                x=COL_EXTRACTED_SCORE, 
                y=group_col, 
                size='Count',
                color=group_col,
                title=f"Frequency of Scores by {group_col}",
                labels={COL_EXTRACTED_SCORE: "Extracted Score", group_col: group_col}
            )
            # Increase max bubble size
            fig.update_traces(marker=dict(sizeref=2. * max(counts['Count']) / (40.**2), sizemode='area'))
        else:
            fig = px.histogram(
                df, 
                x=COL_EXTRACTED_SCORE, 
                title="Frequency of Scores",
                nbins=20
            )
            fig.update_layout(yaxis_title="Count")
        
        fig.update_layout(xaxis_title="Extracted Score", template="plotly_white")
        return fig

    # --- 3. Subject Analysis Plots ---
    
    def render_question_plot(question_col):
        df = filtered_df_pre()
        if df.empty or not question_col:
            return None
            
        if question_col not in df.columns:
            return None
            
        group_col = input.group_by_pre()
        
        if group_col != "None":
            # Bubble Plot: x=Answer, y=Filter, size=Count
            df = df.dropna(subset=[question_col, group_col])
            if df.empty: return None
            
            # Aggregate counts for bubble size
            counts = df.groupby([question_col, group_col]).size().reset_index(name='Count')
            
            fig = px.scatter(
                counts,
                x=question_col,
                y=group_col,
                size='Count',
                color=group_col,
                title=f"Answer Distribution for {question_col} by {group_col}",
                labels={question_col: "Answer Option", group_col: group_col}
            )
            # Increase max bubble size for better visibility
            fig.update_traces(marker=dict(sizeref=2. * max(counts['Count']) / (40.**2), sizemode='area'))
        else:
            df = df.dropna(subset=[question_col])
            if df.empty:
                return None

            # Standard bar chart of counts if no filter
            fig = px.histogram(
                df,
                x=question_col,
                title=f"Answer Distribution for {question_col}",
                labels={question_col: "Answer Option"}
            )
            fig.update_layout(yaxis_title="Count")
            
        fig.update_layout(template="plotly_white")
        return fig

    @render_widget
    def plot_english():
        return render_question_plot(input.q_english())

    @render_widget
    def plot_math():
        return render_question_plot(input.q_math())

    @render_widget
    def plot_science():
        return render_question_plot(input.q_science())
        
    @render_widget
    def plot_logic():
        return render_question_plot(input.q_logic())

app = App(app_ui, server)
