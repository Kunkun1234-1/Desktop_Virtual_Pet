from PIL import Image, ImageDraw, ImageFont
import os
import sys

# 导入路径工具
if __name__ != "__main__":
    from .path_utils import get_resource_path
else:
    # 独立运行时的备用方案
    def get_resource_path(relative_path):
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), relative_path)

def create_pet_image(state, color, expression_type):
    # Create a 300x300 transparent image
    img = Image.new('RGBA', (300, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # Draw body (Circle)
    # Center: 150, 150. Radius: 100
    left_up_point = (50, 50)
    right_down_point = (250, 250)
    draw.ellipse([left_up_point, right_down_point], fill=color, outline=(0,0,0,255), width=3)
    
    # Draw Eyes
    eye_color = (0, 0, 0, 255)
    
    if expression_type == "idle":
        # Normal eyes
        draw.ellipse([(100, 120), (120, 140)], fill=eye_color)
        draw.ellipse([(180, 120), (200, 140)], fill=eye_color)
        # Smile
        draw.arc([(100, 150), (200, 200)], start=0, end=180, fill=eye_color, width=3)
        
    elif expression_type == "working":
        # Glasses line
        draw.line([(80, 130), (220, 130)], fill=(0,0,0,255), width=2)
        # Eyes behind glasses
        draw.ellipse([(90, 120), (130, 140)], outline=(0,0,0,255), width=2)
        draw.ellipse([(170, 120), (210, 140)], outline=(0,0,0,255), width=2)
        # Straight mouth
        draw.line([(120, 180), (180, 180)], fill=eye_color, width=3)
        
    elif expression_type == "listening":
        # Big eyes
        draw.ellipse([(100, 110), (130, 140)], fill=eye_color)
        draw.ellipse([(170, 110), (200, 140)], fill=eye_color)
        # O mouth
        draw.ellipse([(135, 170), (165, 200)], outline=eye_color, width=3)
        # Headphones hint
        draw.arc([(40, 100), (260, 200)], start=180, end=0, fill=(50, 50, 50, 255), width=10)

    elif expression_type == "thinking":
        # Look up eyes
        draw.ellipse([(100, 110), (120, 130)], fill=eye_color)
        draw.ellipse([(180, 110), (200, 130)], fill=eye_color)
        # Squiggly mouth
        draw.line([(120, 180), (140, 170), (160, 180), (180, 170)], fill=eye_color, width=3)
        # Dots
        draw.ellipse([(220, 80), (230, 90)], fill=(100, 100, 100, 255))
        draw.ellipse([(240, 60), (260, 80)], fill=(100, 100, 100, 255))

    elif expression_type == "speaking":
        # Happy eyes
        draw.arc([(100, 120), (130, 140)], start=180, end=0, fill=eye_color, width=3)
        draw.arc([(170, 120), (200, 140)], start=180, end=0, fill=eye_color, width=3)
        # Open mouth
        draw.chord([(120, 160), (180, 220)], start=0, end=180, fill=(200, 100, 100, 255), outline=eye_color, width=3)

    # Save
    filename = get_resource_path(f"assets/pet_{expression_type}.png")
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    img.save(filename, "PNG")
    print(f"Generated {filename}")

def main():
    if not os.path.exists("assets"):
        os.makedirs("assets")
        
    # Colors (RGBA)
    blue = (100, 150, 255, 255)
    orange = (255, 150, 100, 255)
    green = (100, 255, 100, 255)
    purple = (200, 100, 255, 255)
    yellow = (255, 255, 100, 255)
    
    create_pet_image(None, blue, "idle")
    create_pet_image(None, orange, "working")
    create_pet_image(None, green, "listening")
    create_pet_image(None, purple, "thinking")
    create_pet_image(None, yellow, "speaking")

if __name__ == "__main__":
    main()
