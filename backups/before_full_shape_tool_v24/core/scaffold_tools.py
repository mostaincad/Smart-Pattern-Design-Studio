import json
from pathlib import Path
from core.tool_registry import ToolRegistry, MainToolSpec, SubToolSpec

FULL_90_PLUS_TOOLS = {
    "Pattern_Management": ("Pattern Management", [
        "New_Pattern", "Open_Project", "Save_Project", "Save_As", "Import_DXF", "Export_DXF",
        "Export_PDF", "Export_PLT", "Copy_Piece", "Mirror_Flip_Piece", "Delete_Piece",
        "Rename_Piece", "Set_Piece_Code", "Piece_Quantity", "Fabric_Category"
    ]),
    "Drafting_Tools": ("Drafting Tools", [
        "Parallel", "Edit_Parallel", "Draw_Line_Polygon", "Draw_Smooth_Curve",
        "Draw_Rectangle", "Draw_Circle", "Draw_Arc", "Add_Internal_Point",
        "Add_Point_On_Line", "Extract_Piece", "Cut_Split_Piece", "Join_Merge_Piece",
        "Trace_Contour", "Set_Text_Line_Name", "Delete_Internal_Line"
    ]),
    "Geometry_Editing": ("Geometry Editing", [
        "Select_Move_Point", "Multi_Point_Box_Select", "Insert_Point", "Delete_Point",
        "Convert_Line_To_Curve", "Convert_Curve_To_Line", "Tangent_90_Deg",
        "Smooth_Bezier_Curve", "Modify_Curve_Length", "Toggle_Curve_Handles",
        "Toggle_Ghost_Contour", "Align_Points_Horizontal", "Align_Points_Vertical",
        "Extend_Trim_Line", "Fillet_Corner_Round"
    ]),
    "Garment_Construction": ("Garment Construction", [
        "Add_Seam_Allowance", "Remove_Seam_Allowance", "Corner_Miter_Seam",
        "Add_Notch_At_Point", "Intersection_Notch", "Reposition_Notch", "Delete_Notch",
        "Add_Drill_Hole", "Add_Button_Mark", "Set_Grainline", "Set_Fold_Line",
        "Symmetric_Piece_Fold", "Create_Pleat", "Create_Dart", "Facing_Binding"
    ]),
    "Shape_Generator": ("Shape Generator", [
        "T_Shirt_Block", "Polo_Shirt_Block", "Formal_Shirt_Block", "Trouser_Block",
        "Basic_Sleeve_Block", "Collar_Stand_Block", "Cuff_Block", "Pocket_Block",
        "Hood_Block", "Skirt_Block", "Excel_Spec_To_Pattern"
    ]),
    "Grading": ("Grading", [
        "Grade_Rule_Table", "Base_Size_Selector", "Nested_Size_Preview",
        "Clear_Nested_Overlay", "Copy_Grade_Rule", "Flip_Grade_Rule_X",
        "Flip_Grade_Rule_Y", "Equal_Step_Grading", "Stack_By_Point",
        "Export_Graded_Sizes"
    ]),
    "Measurement_Verification": ("Measurement & Verification", [
        "Point_To_Point_Distance", "Edge_Length_Check", "Curve_Arc_Length",
        "Seam_Walk_Comparison", "Perimeter_Area_Check", "Angle_Measurement",
        "Toggle_Live_Dimensions", "Unit_Switch_MM_CM_INCH", "Spec_Tolerance_Audit",
        "Production_Techpack_Report"
    ])
}

def scaffold_full_90_plus(root_str: str = r"C:\Users\Mostain\SmartPatternDesignStudio"):
    root = Path(root_str)
    tools_dir = root / "Tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    reg = ToolRegistry(root_str)

    for folder_key, (display_name, subs) in FULL_90_PLUS_TOOLS.items():
        t_dir = tools_dir / folder_key
        for sub_dir in ("ui", "controller", "logic", "geometry", "sub_tools", "tests", "docs"):
            (t_dir / sub_dir).mkdir(parents=True, exist_ok=True)
            if sub_dir != "docs":
                (t_dir / sub_dir / "__init__.py").write_text("", encoding="utf-8")
        (t_dir / "__init__.py").write_text("", encoding="utf-8")

        m_spec = MainToolSpec(tool_id=folder_key.lower(), name=display_name, version="1.0.0", folder=f"Tools/{folder_key}")
        reg.register_main_tool(m_spec)

        for st in subs:
            st_dir = t_dir / "sub_tools" / st
            st_dir.mkdir(parents=True, exist_ok=True)
            (st_dir / "__init__.py").write_text("", encoding="utf-8")
            mod_file = st_dir / "module.py"
            if not mod_file.exists():
                mod_file.write_text(
                    f'MODULE_ID = "{folder_key.lower()}.{st.lower()}"\n'
                    f'MODULE_NAME = "{st.replace("_", " ")}"\n'
                    f'VERSION = "1.0.0"\n\n'
                    f'def get_metadata() -> dict:\n'
                    f'    return {{"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}}\n',
                    encoding="utf-8",
                )
            test_file = st_dir / "test_module.py"
            if not test_file.exists():
                test_file.write_text(
                    f'from Tools.{folder_key}.sub_tools.{st}.module import get_metadata\n\n'
                    f'def test_isolated_metadata():\n'
                    f'    meta = get_metadata()\n'
                    f'    assert meta["isolated"] is True\n',
                    encoding="utf-8",
                )
            reg.register_sub_tool(
                folder_key.lower(),
                SubToolSpec(
                    subtool_id=f"{folder_key.lower()}.{st.lower()}",
                    name=st.replace("_", " "),
                    version="1.0.0",
                    folder=f"Tools/{folder_key}/sub_tools/{st}",
                    dependencies=["core.units", "models.project"],
                ),
            )

    manifest_path = reg.export_manifest()
    total_sub = sum(len(t.sub_tools) for t in reg.tools.values())
    print(f"FULL ARCHITECTURE READY! Main Categories: {len(reg.tools)} | Total Isolated Sub-Tools: {total_sub}")
    print("Manifest saved at:", manifest_path)

if __name__ == "__main__":
    scaffold_full_90_plus()
