from flask import Flask, request, render_template, jsonify
import pandas as pd
import json
import plotly.express as px
import plotly
import os

# --- 1. INITIALIZE APP AND CONFIGURATION ---
app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SECRET_KEY'] = 'your_strong_secret_key' 

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Global storage for the last uploaded dataframe for use in simulations
global_df = None 

# --- 2. MAIN ROUTES ---

@app.route('/')
def index():
    """Serves the main single-file HTML application."""
    # Note: Flask will look for index.html in a 'templates' folder. 
    # For this environment, we assume the HTML file is served correctly by the infrastructure.
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    """
    Handles CSV upload, parses it, stores it globally, and generates initial Plotly charts.
    Required CSV columns: Year, Food Security Index, Country, and one Impact Metric.
    """
    global global_df
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    try:
        # Read file directly from stream without saving (more efficient, better practice)
        df = pd.read_csv(file.stream)
        
        # Validate and store data
        global_df = df.copy() 
        
        # Check for minimum required columns
        required_cols = ['Year', 'Food Security Index', 'Country']
        if not set(required_cols).issubset(df.columns):
            return jsonify({'error': f"CSV must contain columns: {', '.join(required_cols)}"}), 400
        
        # Determine the primary impact metric
        available_metrics = [col for col in df.columns if col not in required_cols]
        if not available_metrics:
            return jsonify({'error': "CSV requires at least one additional column (e.g., 'Crop Yield', 'Rainfall')."}), 400
            
        impact_metric = available_metrics[0]
        
        charts = {}

        # Prepare grouped data for Bar, Pie, and Box plots
        df_grouped_mean = df.groupby('Country')[impact_metric].mean().reset_index().sort_values(by=impact_metric, ascending=False)
        df_grouped_sum = df.groupby('Country')[impact_metric].sum().reset_index().sort_values(by=impact_metric, ascending=False)

        # --- 1. SCATTER PLOT (Primary Trend) ---
        fig_scatter = px.scatter(
            df, 
            x='Year', 
            y='Food Security Index', 
            color='Food Security Index', 
            hover_data=['Country', impact_metric],
            title='1. Food Security Index Trend Over Time',
            template='plotly_dark',
            color_continuous_scale=px.colors.sequential.Viridis
        )
        charts['scatter'] = {
            'graphJSON': json.dumps(fig_scatter, cls=plotly.utils.PlotlyJSONEncoder),
            'description': 'Trend analysis: Index value is shown by color intensity and marker size.'
        }
        
        # --- 2. BAR CHART (Comparison) ---
        fig_bar = px.bar(
            df_grouped_mean, 
            x='Country', 
            y=impact_metric, 
            color=impact_metric, 
            title=f'2. Average {impact_metric} by Country',
            color_continuous_scale=px.colors.sequential.Plasma,
            template='seaborn'
        )
        charts['bar'] = {
            'graphJSON': json.dumps(fig_bar, cls=plotly.utils.PlotlyJSONEncoder),
            'description': f'Comparison of mean {impact_metric} values across all countries.'
        }
        
        # --- 3. PIE CHART (Distribution) ---
        # Limit countries shown in the pie chart for readability, grouping the rest
        if len(df_grouped_sum) > 10:
             df_top = df_grouped_sum.head(9)
             # Use iloc to safely access and sum the remaining rows
             other_sum = df_grouped_sum.iloc[9:][impact_metric].sum()
             # Use pd.concat and ignore_index for safe row insertion instead of .loc
             new_row = pd.DataFrame([['Other Countries', other_sum]], columns=df_grouped_sum.columns)
             df_grouped_sum = pd.concat([df_top, new_row], ignore_index=True)
             
        fig_pie = px.pie(
            df_grouped_sum, 
            names='Country', 
            values=impact_metric, 
            title=f'3. Total Distribution of {impact_metric}',
            template='plotly_white',
            hole=0.3,
            color_discrete_sequence=px.colors.sequential.RdBu
        )
        charts['pie'] = {
            'graphJSON': json.dumps(fig_pie, cls=plotly.utils.PlotlyJSONEncoder),
            'description': f'Distribution analysis: Shows the percentage share of the total {impact_metric} by country.'
        }

        # --- 4. BOX PLOT (Statistical Spread) ---
        fig_box = px.box(
            df, 
            x='Country', 
            y=impact_metric, 
            color='Country',
            title=f'4. Statistical Spread of {impact_metric} by Country',
            template='plotly_white',
            color_discrete_sequence=px.colors.qualitative.Bold
        )
        charts['box'] = {
            'graphJSON': json.dumps(fig_box, cls=plotly.utils.PlotlyJSONEncoder),
            'description': f'Statistical analysis: Shows median, quartiles, and outliers for {impact_metric} in each country.'
        }

        return jsonify({
            'data_preview': df.head().to_html(classes='min-w-full divide-y divide-gray-200'),
            'charts': charts,
            'metric_name': impact_metric
        })

    except Exception as e:
        print(f"Server Error in /upload: {e}")
        return jsonify({'error': f'Server processing failed. Error: {str(e)}'}), 500


@app.route('/simulate', methods=['POST'])
def run_simulation():
    """
    Feature 3: Scenario Simulator - Calculates projected changes based on global factors.
    Uses the globally stored dataframe (global_df).
    """
    global global_df
    if global_df is None:
        return jsonify({'error': 'Please upload a CSV file first to run the simulation.'}), 400

    try:
        data = request.json
        temp_rise = data.get('temp_rise', 1) # +1°C default
        rainfall_reduction = data.get('rainfall_reduction', 0) # 0% default
        sustainability_improvement = data.get('sustainability_improvement', 0) # 0% default

        # Get the primary impact metric name
        metric_name = [col for col in global_df.columns if col not in ['Year', 'Food Security Index', 'Country']][0]

        # --- Simple Scenario Calculation Logic (Conceptual/Placeholder) ---
        # Factors are normalized for the conceptual model:
        # Risk Factor: Temperature Rise has a high impact, Rainfall Reduction has a moderate impact.
        risk_factor = (temp_rise * 0.15) + (rainfall_reduction * 0.02)
        
        # Intervention Factor: Sustainability Improvement provides a positive lift.
        intervention_factor = sustainability_improvement * 0.05
        
        sim_df = global_df.copy()
        
        # Calculate Projected FSI: Original FSI - (Risk * FSI) + (Intervention * constant)
        sim_df['Projected FSI'] = sim_df['Food Security Index'] - (sim_df['Food Security Index'] * risk_factor) + (intervention_factor * 10)
        sim_df['Projected FSI'] = sim_df['Projected FSI'].clip(lower=0, upper=100) 

        # Calculate Projected Metric: Original Metric * (1 - Risk) * (1 + Intervention)
        sim_df[f'Projected {metric_name}'] = sim_df[metric_name] * (1 - risk_factor) * (1 + intervention_factor)
        
        # Group data for visualization (mean FSI by country)
        df_projection = sim_df.groupby('Country')[['Food Security Index', 'Projected FSI']].mean().reset_index()
        
        # Rename columns for better legend display in Plotly
        df_projection.rename(
            columns={'Food Security Index': 'Baseline FSI', 'Projected FSI': 'Scenario FSI'}, 
            inplace=True
        )
        
        # --- Generate Projection Chart (Grouped Bar Chart) ---
        fig_proj = px.bar(
            df_projection, 
            x='Country', 
            y=['Baseline FSI', 'Scenario FSI'], 
            barmode='group',
            title=f'Scenario Simulation: FSI Change (T: +{temp_rise}°C, R: {rainfall_reduction}%, S: +{sustainability_improvement}%)',
            template='plotly_dark'
        )
        
        # Improve layout for better display
        fig_proj.update_layout(yaxis_title="Food Security Index (0-100)", xaxis_title="Country")
        
        projection_chart_json = json.dumps(fig_proj, cls=plotly.utils.PlotlyJSONEncoder)

        # Return key summary data
        summary_fsi = df_projection['Scenario FSI'].mean()
        baseline_fsi = df_projection['Baseline FSI'].mean()
        
        return jsonify({
            'chart': projection_chart_json,
            'summary': {
                'avg_fsi': round(summary_fsi, 2),
                'change': round(summary_fsi - baseline_fsi, 2),
                'risk': round(risk_factor * 100, 1),
                'intervention': round(intervention_factor * 100, 1)
            }
        })

    except Exception as e:
        print(f"Server Error in /simulate: {e}")
        return jsonify({'error': f'Simulation failed. Error: {str(e)}'}), 500

# --- 3. NEW ROUTE: GENERATE MAP ---
@app.route('/map', methods=['GET'])
def generate_map():
    """
    Generates a Plotly Choropleth map based on the average Food Security Index (FSI)
    of the globally stored dataframe. Requires 'Country' and 'Food Security Index' columns.
    """
    global global_df
    if global_df is None:
        return jsonify({'error': 'Please upload a CSV file first to generate the map.'}), 400

    try:
        # Calculate the average FSI per country
        df_map = global_df.groupby('Country')['Food Security Index'].mean().reset_index()
        df_map.rename(columns={'Food Security Index': 'Average FSI'}, inplace=True)
        
        # Check for sufficient data
        if df_map.empty:
            return jsonify({'error': 'Map generation failed: No data after grouping.'}), 500

        # Generate the Choropleth map
        fig_map = px.choropleth(
            df_map, 
            locations='Country', 
            locationmode='country names', # Essential for matching country names to map boundaries
            color='Average FSI',
            hover_name='Country',
            color_continuous_scale=px.colors.sequential.YlGnBu, # Yellow-Green-Blue scale
            title='Global Food Security Index by Country (Average)',
            template='plotly_dark'
        )

        fig_map.update_layout(
            margin={"r":0,"t":50,"l":0,"b":0},
            coloraxis_colorbar=dict(title="Avg. FSI")
        )

        map_json = json.dumps(fig_map, cls=plotly.utils.PlotlyJSONEncoder)

        return jsonify({
            'chart': map_json,
            'summary_fsi': round(df_map['Average FSI'].mean(), 2)
        })

    except Exception as e:
        print(f"Server Error in /map: {e}")
        return jsonify({'error': f'Map generation failed. Error: {str(e)}'}), 500

# --- 4. RUN THE APP ---
if __name__ == '__main__':
    # Flask will be run by the platform, so this is mostly for local testing
    app.run(debug=True)
