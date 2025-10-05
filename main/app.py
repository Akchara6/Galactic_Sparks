from flask import Flask, request, jsonify
from flask_cors import CORS
import os, requests, math

app = Flask(__name__)
CORS(app)

NASA_KEY = 'NpVcx6zeoYPiqPBw7myTZLCgtKDUXj7qX4DhMxnR'

SAMPLE_DATA = [
    {
        "id": "1",
        "name": "Impactor-2025",
        "estimated_diameter": {"meters": {"estimated_diameter_min": 140, "estimated_diameter_max": 160}},
        "close_approach_data": [{"relative_velocity": {"kilometers_per_second": "12"}, "close_approach_date": "2025-10-04", "miss_distance": {"lunar": "10"}}],
        "is_potentially_hazardous_asteroid": True
    },
    {
        "id": "2",
        "name": "Rocky-81",
        "estimated_diameter": {"meters": {"estimated_diameter_min": 35, "estimated_diameter_max": 45}},
        "close_approach_data": [{"relative_velocity": {"kilometers_per_second": "7.2"}, "close_approach_date": "2024-08-12", "miss_distance": {"lunar": "45"}}],
        "is_potentially_hazardous_asteroid": False
    },
]

@app.route('/api/neos')
def get_neos():
    page = request.args.get('page', '0')
    try:
        r = requests.get('https://api.nasa.gov/neo/rest/v1/neo/browse', params={'page': page, 'api_key': NASA_KEY}, timeout=10)
        r.raise_for_status()
        data = r.json()
        neos = data.get('near_earth_objects')
        if not isinstance(neos, list) or len(neos) == 0:
            # sometimes API returns dict: handle defensively
            if isinstance(data.get('near_earth_objects'), dict):
                neos = list(data['near_earth_objects'].values())
        if not neos:
            raise ValueError('Empty NEO list')
        return jsonify({'source': 'nasa', 'neos': neos})
    except Exception as e:
        print('NEO fetch failed, returning sample data:', e)
        return jsonify({'source': 'sample', 'neos': SAMPLE_DATA})

@app.route('/api/neo/<neo_id>')
def get_neo(neo_id):
    try:
        r = requests.get(f'https://api.nasa.gov/neo/rest/v1/neo/{neo_id}', params={'api_key': NASA_KEY}, timeout=10)
        r.raise_for_status()
        return jsonify(r.json())
    except Exception as e:
        print('NEO lookup failed, searching sample for id:', neo_id, e)
        for s in SAMPLE_DATA:
            if s.get('id') == neo_id or s.get('name') == neo_id:
                return jsonify(s)
        return jsonify({'error': 'not_found'}), 404

# Simulation endpoint: accepts neoId OR custom diameter and velocity
@app.route('/api/simulate', methods=['POST'])
def simulate():
    body = request.get_json(force=True)
    neo_id = body.get('neoId')
    diameter_m = body.get('diameter_m')
    velocity_km_s = body.get('velocity_km_s')
    angle_deg = body.get('angle_deg', 45)
    impact_location = body.get('impact_location', 'ocean')

    # if neo_id provided, attempt to fetch details
    if neo_id and (not diameter_m or not velocity_km_s):
        try:
            # try NASA lookup
            r = requests.get(f'https://api.nasa.gov/neo/rest/v1/neo/{neo_id}', params={'api_key': NASA_KEY}, timeout=10)
            r.raise_for_status()
            neo = r.json()
        except Exception:
            # fallback to sample
            neo = next((s for s in SAMPLE_DATA if s.get('id') == neo_id or s.get('name') == neo_id), None)
        if neo:
            diam_min = neo.get('estimated_diameter', {}).get('meters', {}).get('estimated_diameter_min', 0)
            diam_max = neo.get('estimated_diameter', {}).get('meters', {}).get('estimated_diameter_max', diam_min)
            diameter_m = diameter_m or ((diam_min + diam_max) / 2)
            vel_str = neo.get('close_approach_data', [])[0].get('relative_velocity', {}).get('kilometers_per_second', '0') if neo.get('close_approach_data') else '0'
            velocity_km_s = velocity_km_s or float(vel_str)

    # validate
    if not diameter_m or not velocity_km_s:
        return jsonify({'error': 'missing_parameters', 'message': 'Provide neoId or diameter_m and velocity_km_s'}), 400

    # compute energy and crater
    rho = 3000.0
    r_m = diameter_m / 2.0
    volume = (4.0/3.0) * math.pi * (r_m ** 3)
    mass = rho * volume
    v = velocity_km_s * 1000.0
    energyJ = 0.5 * mass * (v ** 2)
    megatons = energyJ / 4.184e15
    crater = max(1.0, (mass ** (1.0/3.0)) * (v ** 0.44) * 0.13)

    # heuristics
    tsunami = None
    if impact_location.lower() in ['ocean', 'sea'] and diameter_m > 20:
        tsunami = 'Possible tsunami — coastal impact risk'
    seismic = 'Minor' if megatons < 0.01 else ('Regional' if megatons < 1 else 'Major')

    result = {
        'input': {'neoId': neo_id, 'diameter_m': diameter_m, 'velocity_km_s': velocity_km_s, 'angle_deg': angle_deg, 'impact_location': impact_location},
        'energyJ': energyJ,
        'megatons': megatons,
        'crater_m': crater,
        'tsunami': tsunami,
        'seismic': seismic
    }

    return jsonify(result)

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    print(f'Starting backend on http://0.0.0.0:{port} (NASA_KEY set: {NASA_KEY != "DEMO_KEY"})')
    app.run(host='0.0.0.0', port=port, debug=True)
