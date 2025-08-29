# app.py
# A simple geometric solver using Flask and SymPy.
# To run this, you need to install Flask, sympy, and gunicorn:
# pip install Flask sympy gunicorn

from flask import Flask, request, jsonify
from sympy import Point, Line, Circle, intersection, sympify, N
from sympy.geometry import Ray, Segment
import base64
import re

app = Flask(__name__)

# --- Helper for SVG Generation ---
def generate_svg(elements, width=400, height=400, padding=40):
    svg_elements = []

    # Calculate content bounding box to scale SVG correctly
    min_x, max_x = float('inf'), float('-inf')
    min_y, max_y = float('inf'), float('-inf')

    # Collect all points to determine bounds
    all_points = []
    for elem in elements:
        if elem['type'] == 'point':
            all_points.append((elem['x'], elem['y']))
        elif elem['type'] == 'circle':
            all_points.append((elem['cx'], elem['cy']))
        elif elem['type'] == 'line':
            all_points.append((elem['x1'], elem['y1']))
            all_points.append((elem['x2'], elem['y2']))

    if all_points:
        min_x = min(p[0] for p in all_points)
        max_x = max(p[0] for p in all_points)
        min_y = min(p[1] for p in all_points)
        max_y = max(p[1] for p in all_points)
    else: # Default bounds if no elements to avoid errors
        min_x, max_x = 0, width
        min_y, max_y = 0, height

    # Add padding to bounds
    min_x -= padding
    max_x += padding
    min_y -= padding
    max_y += padding

    # Ensure min/max are not equal (e.g., single point)
    if min_x == max_x: max_x += 100
    if min_y == max_y: max_y += 100

    # Determine scaling factor
    view_width = max_x - min_x
    view_height = max_y - min_y
    scale_x = width / view_width
    scale_y = height / view_height
    scale = min(scale_x, scale_y)

    # Apply scaling and translation to each element
    def transform_x(val): return (val - min_x) * scale
    def transform_y(val): return (val - min_y) * scale

    for elem in elements:
        if elem['type'] == 'point':
            svg_elements.append(f'<circle cx="{transform_x(elem["x"])}" cy="{transform_y(elem["y"])}" r="3" fill="red"/>')
            if 'label' in elem:
                svg_elements.append(f'<text x="{transform_x(elem["x"]) + 5}" y="{transform_y(elem["y"]) - 5}" font-family="Arial" font-size="12" fill="black">{elem["label"]}</text>')
        elif elem['type'] == 'line':
            line_style = ''
            if 'isTangent' in elem and elem['isTangent']:
                line_style = 'stroke-dasharray="5,3"'
            svg_elements.append(f'<line x1="{transform_x(elem["x1"])}" y1="{transform_y(elem["y1"])}" x2="{transform_x(elem["x2"])}" y2="{transform_y(elem["y2"])}" stroke="blue" stroke-width="2" {line_style}/>')
        elif elem['type'] == 'circle':
            svg_elements.append(f'<circle cx="{transform_x(elem["cx"])}" cy="{transform_y(elem["cy"])}" r="{elem["r"] * scale}" stroke="black" stroke-width="2" fill="none"/>')
        elif elem['type'] == 'angle':
            # Angle drawing is complex and often needs separate geometry for arcs,
            # for now, we'll just show the label at the vertex for simplicity
            svg_elements.append(f'<text x="{transform_x(elem["vertex_x"])}" y="{transform_y(elem["vertex_y"]) + 15}" font-family="Arial" font-size="10" fill="green" text-anchor="middle">{elem["degrees"]}°</text>')


    svg_content = f"""
    <svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">
      <rect width="100%" height="100%" fill="white"/>
      {''.join(svg_elements)}
    </svg>
    """
    return svg_content

# --- Geometric Solver Logic ---
def solve_geometric_description(description):
    elements_to_draw = []
    
    # SymPy geometric objects
    sympy_points = {}
    sympy_circles = {}
    
    # Regex patterns
    point_pattern = r'\b([A-Z])\b(?=\s*(?:point|vertex|center|corner|o))'
    circle_pattern = r'circle\s*(?:with)?\s*center\s*([A-Z])(?:\s*and)?(?:\s*radius\s*(\d+\.?\d*))?'
    line_pattern = r'(?:line|chord|segment|diameter)\s*([A-Z])([A-Z])'
    tangent_pattern = r'tangent\s*(?:line)?\s*([A-Z])([A-Z])\s*(?:touches|at)\s*(?:the\s*circle\s*at\s*)?point\s*([A-Z])'
    angle_pattern = r'angle\s*(?:<)?([A-Z])([A-Z])([A-Z])(?:>)?\s*(?:is)?\s*(\d+\.?\d*)°'
    length_pattern = r'length\s*([A-Z])([A-Z])\s*(?:is|=)?\s*(\d+\.?\d*)'

    # 1. Parse points and assign initial positions
    named_points = set(re.findall(point_pattern, description, re.IGNORECASE))
    all_referred_points = set()

    for match in re.finditer(line_pattern, description, re.IGNORECASE):
        all_referred_points.add(match.group(1))
        all_referred_points.add(match.group(2))
    for match in re.finditer(tangent_pattern, description, re.IGNORECASE):
        all_referred_points.add(match.group(1))
        all_referred_points.add(match.group(2))
        all_referred_points.add(match.group(3))
    for match in re.finditer(angle_pattern, description, re.IGNORECASE):
        all_referred_points.add(match.group(1))
        all_referred_points.add(match.group(2))
        all_referred_points.add(match.group(3))
    for match in re.finditer(length_pattern, description, re.IGNORECASE):
        all_referred_points.add(match.group(1))
        all_referred_points.add(match.group(2))
    for match in re.finditer(circle_pattern, description, re.IGNORECASE):
        all_referred_points.add(match.group(1))

    unique_points = sorted(list(named_points.union(all_referred_points)))

    center_x, center_y = 200, 200
    base_radius = 80
    
    # Assign initial default positions for all points
    # Spread points around a circle to avoid initial overlaps
    for i, p_label in enumerate(unique_points):
        angle = (i * 2 * N(3.14159) / len(unique_points)) if len(unique_points) > 0 else 0
        x = center_x + base_radius * N.cos(angle)
        y = center_y + base_radius * N.sin(angle)
        sympy_points[p_label] = Point(x, y)
        elements_to_draw.append({'type': 'point', 'x': float(x), 'y': float(y), 'label': p_label})

    # 2. Parse and add Circles
    for match in re.finditer(circle_pattern, description, re.IGNORECASE):
        center_label = match.group(1)
        radius = float(match.group(2)) if match.group(2) else base_radius # Default radius if not specified
        if center_label in sympy_points:
            sympy_circles[center_label] = Circle(sympy_points[center_label], radius)
            elements_to_draw.append({
                'type': 'circle',
                'cx': float(sympy_points[center_label].x),
                'cy': float(sympy_points[center_label].y),
                'r': radius
            })

    # 3. Parse and add Lines/Segments
    for match in re.finditer(line_pattern, description, re.IGNORECASE):
        p1_label, p2_label = match.group(1), match.group(2)
        if p1_label in sympy_points and p2_label in sympy_points:
            elements_to_draw.append({
                'type': 'line',
                'x1': float(sympy_points[p1_label].x),
                'y1': float(sympy_points[p1_label].y),
                'x2': float(sympy_points[p2_label].x),
                'y2': float(sympy_points[p2_label].y)
            })

    # Note: SymPy's `intersection` handles geometric relationships.
    # For a fully constrained solver, one would typically use an iterative
    # numerical solver to adjust point coordinates based on all constraints.
    # Here, we're doing a simplified interpretation for visualization.

    # Example of how you would use intersection (not directly for drawing yet)
    # If a problem stated "line AB intersects line CD at point E",
    # you would define lines as SymPy objects and use:
    # line_ab = Line(sympy_points['A'], sympy_points['B'])
    # line_cd = Line(sympy_points['C'], sympy_points['D'])
    # intersect_pt = intersection(line_ab, line_cd)
    # if intersect_pt:
    #     # Adjust point E's coordinates to intersect_pt[0] if E is defined
    #     pass


    # This is a very simplified example. A full solver would:
    # 1. Define all elements (points, lines, circles) as symbolic variables.
    # 2. Define all constraints (e.g., distance, angle, perpendicularity, tangency) as equations.
    # 3. Use a symbolic solver (like SymPy's solve) or an iterative numerical solver
    #    to find the values of the variables that satisfy all constraints.
    # 4. Generate SVG based on the solved coordinates.
    
    # Given the complexity, this function aims to:
    # a. Parse known elements (points, lines, circles with specified centers/radii)
    # b. Represent them in SVG
    # c. Interpret simple relationships for drawing, rather than solving complex systems.

    return generate_svg(elements_to_draw)

@app.route('/generate', methods=['POST'])
def generate_diagram():
    data = request.get_json()
    description = data.get('description', '')

    try:
        svg_content = solve_geometric_description(description)
        # Encode SVG content to base64 for embedding in data URL
        encoded_svg = base64.b64encode(svg_content.encode('utf-8')).decode('utf-8')
        image_url = f"data:image/svg+xml;base64,{encoded_svg}"
        
        return jsonify({"imageUrl": image_url})
    except Exception as e:
        app.logger.error(f"Error generating diagram: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/')
def home():
    return "Geometric Solver is running!"

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
