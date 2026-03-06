from flask import Flask, jsonify

app = Flask(__name__)

@app.route('/api/test')
def test():
    return jsonify({"message": "Test working!"})

@app.route('/api/resumes')
def resumes():
    print("RESUMES ENDPOINT CALLED!")
    return jsonify([])

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=True)
