import os
import subprocess
import threading
import uuid
import re
import json
from flask import Flask, render_template, request, jsonify, Response, send_from_directory

app = Flask(__name__)

# Configuration
OUTPUT_BASE_DIR = os.path.join('static', 'outputs')
os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)

# Task store: { task_id: { 'step': '...', 'status': '...', 'progress': 0, 'output_dir': '...', 'logs': [] } }
tasks = {}

def run_script(task_id, step, input_text):
    task = tasks[task_id]
    script_map = {
        'step1': 'step1_generate.sh',
        'step2': 'step2_expand.sh',
        'step3': 'step3_upscale.sh'
    }
    script_path = script_map[step]
    
    # Create a unique output directory for this specific run
    run_dir = os.path.join(OUTPUT_BASE_DIR, f"{step}_{task_id}")
    os.makedirs(run_dir, exist_ok=True)
    task['output_dir'] = run_dir
    
    try:
        # Ensure the script path is absolute or relative to current dir
        full_script_path = os.path.abspath(script_path)
        
        # Step 1 expects: prompt output_base
        # Step 2 expects: input_image [output_base]
        # Step 3 expects: input_file [output_file]
        
        args = [full_script_path, input_text]
        
        if step == 'step1':
            # We want the files to be INSIDE run_dir. 
            # generate_general.sh appends suffixes to OUTPUT_BASE.
            # So we pass run_dir + "/img" so it becomes run_dir/img_timestamp_seed.png
            args.append(os.path.join(run_dir, "img"))
        elif step == 'step2':
            # expand_script_general.sh uses OUTPUT_BASE as a base for the output filename
            # We pass run_dir + "/expanded"
            args.append(os.path.join(run_dir, "expanded"))
        elif step == 'step3':
            # input_text is the path to the image.
            # We want the output to be in the run_dir.
            filename = os.path.basename(input_text)
            args.append(os.path.join(run_dir, filename))
        
        env = os.environ.copy()
        env['OUTPUT_DIR'] = run_dir
        # Ensure /Users/chazz/.local/bin is in PATH for mflux-generate-qwen etc.
        env['PATH'] = os.environ.get('PATH', '') + ':/Users/chazz/.local/bin'
        
        process = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            bufsize=1
        )

        for line in process.stdout:
            line = line.strip()
            if not line:
                continue
                
            task['logs'].append(line)
            
            # Try to find a percentage in the output for the progress bar
            match = re.search(r'(\d+)%', line)
            if match:
                task['progress'] = int(match.group(1))
        
        process.wait()
        task['status'] = 'completed' if process.returncode == 0 else 'failed'
        task['progress'] = 100
        
    except Exception as e:
        task['status'] = 'error'
        task['logs'].append(f"Error: {str(e)}")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/run/<step>', methods=['POST'])
def run_task(step):
    if step not in ['step1', 'step2', 'step3']:
        return jsonify({'error': 'Invalid step'}), 400
        
    data = request.json
    input_text = data.get('input', '')
    
    task_id = str(uuid.uuid4())
    tasks[task_id] = {
        'step': step,
        'status': 'running',
        'progress': 0,
        'output_dir': None,
        'logs': []
    }
    
    # Start script in a separate thread
    thread = threading.Thread(target=run_script, args=(task_id, step, input_text))
    thread.start()
    
    return jsonify({'task_id': task_id})

@app.route('/progress/<task_id>')
def progress(task_id):
    def generate():
        while task_id in tasks:
            task = tasks[task_id]
            # Format as SSE
            yield f"data: {json.dumps(task)}\n\n"
            if task['status'] in ['completed', 'failed', 'error']:
                break
            import time
            time.sleep(0.5)
            
    return Response(generate(), mimetype='text/event-stream')

@app.route('/outputs/<path:filename>')
def serve_output(filename):
    return send_from_directory(OUTPUT_BASE_DIR, filename)

@app.route('/list_outputs/<task_id>')
def list_outputs(task_id):
    task = tasks.get(task_id)
    if not task or not task['output_dir']:
        return jsonify([])
        
    files = os.listdir(task['output_dir'])
    # Filter for images
    images = [f for f in files if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))]
    
    # Create URLs for the images
    urls = [f"{task['output_dir'].replace(OUTPUT_BASE_DIR, '').lstrip('/')}/{img}" for img in images]
    # Actually, since we serve from OUTPUT_BASE_DIR, the path relative to it is just the subfolder/file
    # Let's fix the URL generation
    
    relative_dir = os.path.relpath(task['output_dir'], OUTPUT_BASE_DIR)
    urls = [os.path.join(relative_dir, img).replace(os.sep, '/') for img in images]
    
    return jsonify(urls)

@app.route('/browser/<path:subpath>')
def browse_outputs(subpath):
    # Normalize and resolve paths to prevent directory traversal
    base_abs = os.path.realpath(OUTPUT_BASE_DIR)
    target_dir = os.path.realpath(os.path.join(base_abs, subpath))
    
    # Security check: Ensure the target directory is actually within OUTPUT_BASE_DIR
    # commonpath returns the longest common sub-path of the sequence of paths.
    # If the common path is the base_abs, then target_dir is inside base_abs.
    try:
        if os.path.commonpath([base_abs, target_dir]) != base_abs:
            return jsonify({'error': 'Unauthorized access'}), 403
    except ValueError:
        return jsonify({'error': 'Invalid path'}), 400
        
    try:
        items = os.listdir(target_dir)
        result = []
        for item in items:
            full_path = os.path.join(target_dir, item)
            is_dir = os.path.isdir(full_path)
            rel_path = os.path.relpath(full_path, base_abs).replace(os.sep, '/')
            
            result.append({
                'name': item,
                'path': rel_path,
                'is_dir': is_dir,
                'is_image': not is_dir and item.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))
            })
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/browser')
@app.route('/browser/')
def browse_root():
    return browse_outputs('')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
