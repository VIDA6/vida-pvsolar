#!/bin/bash
#
# Download and zip research repositories for Vida PVSolar
# Usage: bash scripts/download_research_repos.sh
#

set -e

OUTPUT_DIR="downloads"
SOURCES_DIR="$OUTPUT_DIR/_sources"

echo "=========================================="
echo "Vida PVSolar - Research Repos Downloader"
echo "=========================================="
echo ""

mkdir -p "$SOURCES_DIR"

# Array of repos: name:url
REPOS=(
    "pvlib-python:https://github.com/pvlib/pvlib-python.git"
    "solarfactors:https://github.com/pvlib/solarfactors.git"
    "PyPSA:https://github.com/PyPSA/PyPSA.git"
    "sketchup-ruby-api-tutorials:https://github.com/SketchUp/sketchup-ruby-api-tutorials.git"
    "ruby-api-stubs:https://github.com/SketchUp/ruby-api-stubs.git"
    "ruby-api-docs:https://github.com/SketchUp/ruby-api-docs.git"
    "htmldialog-examples:https://github.com/SketchUp/htmldialog-examples.git"
    "solar-north:https://github.com/SketchUp/solar-north.git"
    "pvsyst_tools:https://github.com/frivollier/pvsyst_tools.git"
    "topo-tessellate:https://github.com/rdudhagra/topo-tessellate.git"
    "self-shadowing-analysis:https://github.com/marcoabreufilho/self-shadowing-analysis.git"
    "sketchup-ai-skill:https://github.com/euphraetes/sketchup-ai-skill.git"
)

echo "Downloading ${#REPOS[@]} repositories..."
echo ""

for repo_entry in "${REPOS[@]}"; do
    IFS=':' read -r name url <<< "$repo_entry"
    repo_path="$SOURCES_DIR/$name"

    if [ -d "$repo_path" ]; then
        echo "[skip] $name (already exists)"
    else
        echo "[clone] $name"
        git clone --depth 1 "$url" "$repo_path" 2>&1 | grep -E "(Cloning|Receiving|Resolving|Unpacking)" || true
    fi
done

echo ""
echo "=========================================="
echo "Creating individual ZIP archives..."
echo "=========================================="
echo ""

cd "$SOURCES_DIR"

for repo_entry in "${REPOS[@]}"; do
    IFS=':' read -r name url <<< "$repo_entry"

    if [ -d "$name" ]; then
        zip_file="../../$OUTPUT_DIR/$name.zip"
        echo "[zip] $name → $OUTPUT_DIR/$name.zip"

        # Remove .git folder to reduce size
        rm -rf "$name/.git" 2>/dev/null || true

        # Create zip file
        zip -r -q "$zip_file" "$name" 2>/dev/null || true

        # Show file size
        if [ -f "$zip_file" ]; then
            size=$(du -h "$zip_file" | cut -f1)
            echo "      ✓ Size: $size"
        fi
    fi
done

cd - > /dev/null

echo ""
echo "=========================================="
echo "Creating master archive..."
echo "=========================================="
echo ""

master_zip="$OUTPUT_DIR/vida-pvsolar-research-repos-all.zip"
echo "[zip] All repos → $master_zip"

cd "$SOURCES_DIR"
zip -r -q "../../$master_zip" . 2>/dev/null || true
cd - > /dev/null

if [ -f "$master_zip" ]; then
    master_size=$(du -h "$master_zip" | cut -f1)
    echo "      ✓ Size: $master_size"
fi

echo ""
echo "=========================================="
echo "Summary"
echo "=========================================="
echo ""
echo "Individual ZIP files:"
ls -lh "$OUTPUT_DIR"/*.zip 2>/dev/null | grep -v "_all.zip" || echo "(No individual archives)"
echo ""
echo "Master ZIP file:"
ls -lh "$OUTPUT_DIR"/*_all.zip 2>/dev/null || echo "(No master archive)"
echo ""
echo "Total downloaded:"
du -sh "$SOURCES_DIR" 2>/dev/null || echo "N/A"
echo ""
echo "Done!"
