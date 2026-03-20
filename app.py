import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.express as px
import pandas as pd

from core.kinematics import KinematicEngine
from core.scheduler import StaticScheduler, CarrierRoute

app = dash.Dash(__name__, external_stylesheets=[dbc.themes.FLATLY])
server = app.server
app.title = "TU Scheduling Simulator"

# Layout 설정 예시 - Bath별 위치 기준 (단위: 미터)
BATH_POSITIONS = {
    'LP': 0.0,
    'Etch_1': 2.0,
    'Etch_2': 4.0,
    'Clean_1': 6.0,
    'Neut': 8.0,
    'Clean_2': 10.0,
    'Dry': 12.0,
    'UP': 14.0
}

app.layout = dbc.Container([
    dbc.Row(dbc.Col(html.H2("TU Scheduling & Simulation WebApp (Phase 1)"), className="my-4")),
    
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Kinematic Parameters (TU 물리설정)"),
                dbc.CardBody([
                    dbc.Label("최대 속도 (Max Velocity, m/s)"),
                    dbc.Input(id="v_max", type="number", value=2.0, step=0.1),
                    dbc.Label("가속도 (Acceleration, m/s²)"),
                    dbc.Input(id="acc", type="number", value=1.0, step=0.1),
                    dbc.Label("감속도 (Deceleration, m/s²)"),
                    dbc.Input(id="dec", type="number", value=1.0, step=0.1),
                    dbc.Label("Pick Time (s)"),
                    dbc.Input(id="pick_t", type="number", value=5.0),
                    dbc.Label("Drop Time (s)"),
                    dbc.Input(id="drop_t", type="number", value=5.0),
                ])
            ], className="mb-4 shadow-sm"),
            
            dbc.Card([
                dbc.CardHeader("Process Times (공정 시간, 초)"),
                dbc.CardBody([
                    dbc.Label("Etch (병렬 평균)"),
                    dbc.Input(id="pt_etch", type="number", value=180),
                    dbc.Label("Clean 1"),
                    dbc.Input(id="pt_clean1", type="number", value=60),
                    dbc.Label("Neutralize"),
                    dbc.Input(id="pt_neut", type="number", value=90),
                    dbc.Label("Clean 2"),
                    dbc.Input(id="pt_clean2", type="number", value=60),
                    dbc.Label("Dry"),
                    dbc.Input(id="pt_dry", type="number", value=120),
                ])
            ], className="mb-4 shadow-sm"),
            
            dbc.Button("스케줄 계산 및 시뮬레이션", id="btn-run", color="primary", className="w-100 mb-4")
        ], md=3),
        
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("단일 TU 스케줄링 시뮬레이션 결과"),
                dbc.CardBody([
                    html.H4(id="txt-takt-time", className="text-success"),
                    html.Hr(),
                    html.H5("TU Schedule Gantt Chart"),
                    dcc.Graph(id="fig-gantt-tu"),
                ])
            ], className="shadow-sm", style={"height": "100%"})
        ], md=9)
    ])
], fluid=True, className="p-4")

import plotly.graph_objects as go

@app.callback(
    [Output("txt-takt-time", "children"), Output("fig-gantt-tu", "figure")],
    [Input("btn-run", "n_clicks")],
    [State("v_max", "value"), State("acc", "value"), State("dec", "value"),
     State("pick_t", "value"), State("drop_t", "value"),
     State("pt_etch", "value"), State("pt_clean1", "value"), State("pt_neut", "value"),
     State("pt_clean2", "value"), State("pt_dry", "value")]
)
def run_simulation(n_clicks, v_max, acc, dec, pick_t, drop_t, pt_etch, pt_clean1, pt_neut, pt_clean2, pt_dry):
    if not n_clicks:
        return "좌측 파라미터 입력 후 버튼을 눌러주세요.", go.Figure()
        
    kin = KinematicEngine(v_max, acc, dec)
    scheduler = StaticScheduler(kin, pick_t, drop_t)
    
    pt_dict = {
        'Etch_1': pt_etch, 'Etch_2': pt_etch,
        'Clean_1': pt_clean1, 'Neut': pt_neut,
        'Clean_2': pt_clean2, 'Dry': pt_dry
    }
    
    routes = []
    # 6대의 Carrier 시뮬레이션 샘플 (병렬 Etch1, 2 번갈아가며 투입)
    for i in range(6):
        if i % 2 == 0:
            r = ['LP', 'Etch_1', 'Clean_1', 'Neut', 'Clean_2', 'Dry', 'UP']
        else:
            r = ['LP', 'Etch_2', 'Clean_1', 'Neut', 'Clean_2', 'Dry', 'UP']
        routes.append(CarrierRoute(i+1, r, pt_dict, BATH_POSITIONS))
        
    # 최적 투입 간격(Takt time) 탐색
    takt = scheduler.find_optimal_takt_time(routes, sweep_range=(50, 1000), step=5)
    
    if takt < 0:
        return "해를 찾지 못했습니다 (Takt limit 1000초 초과 혹은 병목).", go.Figure()
        
    # 결과가 도출되면 전체 Job Timeline 병합
    all_jobs = []
    for i, route in enumerate(routes):
        jobs = scheduler.generate_single_carrier_timeline(i * takt, route)
        all_jobs.extend(jobs)
        
    # Plotly 시각화 형태 데이터 준비 (TU 중심 Gantt)
    base_time = pd.Timestamp('2026-01-01 00:00:00')
    df_data = []
    
    all_jobs = sorted(all_jobs, key=lambda x: x['start_time'])
    
    last_end = 0.0
    last_pos = BATH_POSITIONS['LP']
    
    for i, job in enumerate(all_jobs):
        if i > 0 and job['start_time'] > last_end + 1e-4:
            # Idle 또는 Empty Move 계산
            empty_dist = abs(job['source_pos'] - last_pos)
            empty_t = kin.calculate_time(empty_dist)
            
            idle_end = job['start_time'] - empty_t
            if idle_end > last_end + 1e-3:
                df_data.append({
                    'Task': 'TU (Robot)',
                    'Start': base_time + pd.Timedelta(seconds=last_end),
                    'Finish': base_time + pd.Timedelta(seconds=idle_end),
                    'Status': 'Idle',
                    'Carrier': 'None',
                    'Description': 'Idle'
                })
            
            if empty_t > 0:
                df_data.append({
                    'Task': 'TU (Robot)',
                    'Start': base_time + pd.Timedelta(seconds=max(last_end, idle_end)),
                    'Finish': base_time + pd.Timedelta(seconds=job['start_time']),
                    'Status': 'Empty Move',
                    'Carrier': 'None',
                    'Description': f"Empty moving to {job['source']}"
                })
        
        # 실제 Job
        df_data.append({
            'Task': 'TU (Robot)',
            'Start': base_time + pd.Timedelta(seconds=job['start_time']),
            'Finish': base_time + pd.Timedelta(seconds=job['end_time']),
            'Status': f"Loaded (Carrier {job['carrier_id']})",
            'Carrier': f"Carrier {job['carrier_id']}",
            'Description': f"Carrier {job['carrier_id']}: {job['source']} -> {job['target']}"
        })
        
        last_end = job['end_time']
        last_pos = job['target_pos']
        
    if not df_data:
        return f"🔥 Calculated Optimized Takt Time: {takt} seconds", go.Figure()

    df = pd.DataFrame(df_data)
    
    fig = px.timeline(df, x_start="Start", x_end="Finish", y="Task", color="Status", hover_name="Description", text="Description")
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(xaxis_title="Time", showlegend=True, margin=dict(l=20, r=20, t=30, b=20),
                      xaxis=dict(tickformat="%M:%S"))

    return f"🔥 Calculated Optimized Takt Time: {takt} seconds", fig

if __name__ == '__main__':
    app.run(debug=True, port=8050)
