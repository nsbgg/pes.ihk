# PES IHK - Exam Data Analysis

A Streamlit web application for analyzing and visualizing IHK (Industrie- und Handelskammer) exam data, specifically for IT training programs (FiAE).

## Features

- **Data Visualization**: Interactive charts and graphs for exam statistics
- **State Analysis**: View exam data by different German states
- **Temporal Trends**: Analyze exam results across different exam dates (Sommer/Winter terms)
- **JSON Data Storage**: Structured data storage with support for large datasets

## Project Structure

```text
├── web.py                  # Main Streamlit application
├── data.py                 # Data processing and loading utilities
├── data.json              # Processed exam data
├── ihk.json               # IHK chamber information
└── ihk_all_data.json      # Comprehensive dataset
```

## Installation

### Prerequisites

- Python 3.7+
- pip

### Setup

1. Clone the repository:

   ```bash
   git clone
   ```

2. Install required packages:

   ```bash
   pip install streamlit pandas plotly
   ```

## Running the Application

Start the Streamlit server:

```bash
streamlit run web.py
```

The application will open in your default browser at `http://localhost:8501`

## Data Fetching

The `data.py` script fetches and parses exam statistics from IHK Prüfungsstatistik (pes.ihk.de).

**Output Format:** List of 3 dicts (pm1, pm2, pm3) with totals, notes, AP1/AP2 scores.

**Request URL Parameters:**

- `termin=20262` → Year + Quarter (2 = Summer, 4 = Winter)
- `Beruf=############` → Profession codes
  - Old: `512001000000` (legacy)
  - New: `701701000000` (FiAE)
- `pm1=#&pm2=#&pm3=#` → Location IDs / Chamber IDs (from ihk.json)

## Data Format

### ihk.json

List of IHK chambers with their IDs and names:

```json
[
  {"id": 1, "name": "..."},
  ...
]
```

### ihk_all_data.json

Dictionary with keys like `"20092_512001000000"` containing exam statistics and results.

### Termin Format

Exam dates are encoded as strings:

- `YYYY2`: Summer (Sommer) exam
- `YYYY4`: Winter (Winter) exam
- Example: `20092` = Summer 2009

## Development

The application uses:

- **Streamlit**: Web framework for data applications
- **Pandas**: Data manipulation and analysis
- **Plotly**: Interactive visualization

## Pictures

<img src="./img/daschboard.png">
<img src="./img/poin_overview.png">
