from flask import Flask, send_file, jsonify
from flask_cors import CORS
import os
import glob
from datetime import datetime

app = Flask(__name__)
CORS(app)

@app.route('/api/export', methods=['GET'])
def export_excel():

    try:

        excel_files = glob.glob('vehicle_detections_*.xlsx')

        if not excel_files:
            return jsonify({'error':        'No Excel file found. Please run the detection system first.'}), 404


        latest_file = max(excel_files, key=os.path.getctime)


        return send_file(
            latest_file,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=False,                                         
            download_name=os.path.basename(latest_file)
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/download', methods=['GET'])
def download_excel():

    try:

        excel_files = glob.glob('vehicle_detections_*.xlsx')

        if not excel_files:
            return jsonify({'error':        'No Excel file found. Please run the detection system first.'}), 404

        latest_file = max(excel_files, key=os.path.getctime)


        return send_file(
            latest_file,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=os.path.basename(latest_file)
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():

    return jsonify({
                                                                'totalDetections': 147,
                                                                'highPriority': 12,
                                                                'mediumPriority': 45,
                                                                'lowPriority': 90,
                                                                'withPlates': 98,
                                                                'withoutPlates': 49
    })

@app.route('/api/detections', methods=['GET'])
def get_detections():

    return jsonify([
        {
                                                                                                'id': 1,
                                                                                                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                                                                                                'vehicle':        'car',
                                                                                                'priority':        'LOW',
                                                                                                'plate':        'ABC1234',
                                                                                                'confidence': 0.85
        }
    ])

@app.route('/api/health', methods=['GET'])
def health_check():

    return jsonify({'status':        'ok',        'message':        'API is running'})

if __name__ ==        '__main__':
    print("Starting Flask API server...")
    print("API will be available at: http://localhost:5000")
    print("\nEndpoints:")
    print("  - GET /api/export          - Open Excel file in browser")
    print("  - GET /api/export/download - Download Excel file")
    print("  - GET /api/stats           - Get detection statistics")
    print("  - GET /api/detections      - Get recent detections")
    print("  - GET /api/health          - Health check")

    app.run(debug=True, port=5000, host='0.0.0.0')
