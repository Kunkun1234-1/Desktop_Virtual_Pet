import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "assets/live2d/huohuo")
MODEL3_PATH = os.path.join(MODEL_DIR, "huohuo.model3.json")
VTUBE_PATH = os.path.join(MODEL_DIR, "huohuo.vtube.json")

def main():
    if not os.path.exists(MODEL3_PATH) or not os.path.exists(VTUBE_PATH):
        print("Model files not found.")
        return

    with open(MODEL3_PATH, 'r', encoding='utf-8') as f:
        model3 = json.load(f)

    with open(VTUBE_PATH, 'r', encoding='utf-8') as f:
        vtube = json.load(f)

    file_refs = model3.get("FileReferences", {})
    
    # Initialize containers if not exist
    if "Expressions" not in file_refs:
        file_refs["Expressions"] = []
    
    if "Motions" not in file_refs:
        file_refs["Motions"] = {}

    # Process Hotkeys from VTube Studio
    hotkeys = vtube.get("Hotkeys", [])
    
    for hk in hotkeys:
        action = hk.get("Action")
        file_name = hk.get("File")
        name = hk.get("Name")
        
        if not file_name:
            continue
            
        # Expressions
        if action == "ToggleExpression":
            # Check if already exists
            exists = any(e["File"] == file_name for e in file_refs["Expressions"])
            if not exists:
                exp_name = name if name else file_name.replace(".exp3.json", "")
                file_refs["Expressions"].append({
                    "Name": exp_name,
                    "File": file_name
                })
                print(f"Added Expression: {exp_name} -> {file_name}")

        # Motions
        elif action == "TriggerAnimation":
            motion_group = name if name else file_name.replace(".motion3.json", "")
            # Clean up group name
            motion_group = motion_group.split(".")[0] 
            
            if motion_group not in file_refs["Motions"]:
                file_refs["Motions"][motion_group] = []
            
            # Check if file already in group
            exists = any(m["File"] == file_name for m in file_refs["Motions"][motion_group])
            if not exists:
                file_refs["Motions"][motion_group].append({
                    "File": file_name
                })
                print(f"Added Motion: {motion_group} -> {file_name}")

    # Add Idle motion if exists in vtube
    idle_anim = vtube.get("FileReferences", {}).get("IdleAnimation")
    if idle_anim:
        if "Idle" not in file_refs["Motions"]:
            file_refs["Motions"]["Idle"] = []
        
        exists = any(m["File"] == idle_anim for m in file_refs["Motions"]["Idle"])
        if not exists:
            file_refs["Motions"]["Idle"].append({"File": idle_anim})
            print(f"Added Idle Motion: {idle_anim}")

    # Update model3
    model3["FileReferences"] = file_refs
    
    with open(MODEL3_PATH, 'w', encoding='utf-8') as f:
        json.dump(model3, f, indent=4)
    
    print("Successfully updated huohuo.model3.json")

if __name__ == "__main__":
    main()
