# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests",
# ]
# ///

import argparse
import os
import sys
import zipfile
import re
import shutil
from urllib.parse import urljoin, urlparse
import requests

def clean_filename(title):
    """Converts a title into a safe filename."""
    # Replace non-alphanumeric characters with underscore, ensure lowercase
    clean = re.sub(r'[^a-zA-Z0-9_-]', '_', title).lower()
    # Remove duplicate underscores
    clean = re.sub(r'_+', '_', clean)
    return clean.strip('_')

def fetch_llms_txt(url):
    """Fetches the llms.txt file."""
    print(f"🔍 Fetching {url}...")
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"❌ Error fetching llms.txt: {e}")
        sys.exit(1)

def parse_llms_txt(content, base_url):
    """
    Parses llms.txt markdown to extract the project name, description, and links.
    Returns: title, description, list of (link_title, link_url)
    """
    lines = content.split('\n')
    title = "Documentation Skill"
    description = "A skill created from llms.txt documentation."
    links = []

    current_section = None

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Extract Title (# Title) - usually the first H1
        if line.startswith('# ') and title == "Documentation Skill":
            title = line[2:].strip()

        # Extract Description (> Description)
        elif line.startswith('> ') and description == "A skill created from llms.txt documentation.":
            description = line[2:].strip()

        # Track Sections (## Section) for better file naming/organization if needed
        elif line.startswith('## '):
            current_section = line[2:].strip()

        # Extract Links (- [Name](Url))
        # Regex captures: [1] Title, [2] URL
        match = re.search(r'- \[(.*?)\]\((.*?)\)', line)
        if match:
            link_title = match.group(1)
            link_href = match.group(2)

            # Handle relative URLs
            full_url = urljoin(base_url, link_href)

            # Append section to title if available for clarity
            final_title = f"{current_section} - {link_title}" if current_section else link_title
            links.append((final_title, full_url))

    return title, description, links

def generate_skill_md(name, description, file_map):
    """Creates the content for SKILL.md."""

    # Escape quotes for YAML
    safe_desc = description.replace('"', '\\"').replace('\n', ' ')[:200]

    # YAML Frontmatter
    md_content = f"""---
name: "{name}"
description: "{safe_desc}"
version: 1.0.0
---

"""
    # System Instructions
    md_content += f"# Overview\n"
    md_content += f"You are an expert on **{name}**. Your knowledge comes from the official documentation provided in the `resources/` folder.\n\n"

    md_content += "## Instructions\n"
    md_content += "1. When answering questions about this topic, PRIORITIZE the information found in the attached resources.\n"
    md_content += "2. If the user asks for specific implementation details, refer to the relevant file listed below.\n"
    md_content += "3. Do not hallucinate features not present in the provided documentation.\n\n"

    md_content += "## Knowledge Map\n"
    md_content += "The following documentation files are available to you in the `resources/` directory:\n\n"

    for title, filename in file_map.items():
        md_content += f"- **{title}**: `resources/{filename}`\n"

    return md_content

def main():
    parser = argparse.ArgumentParser(
        prog="llmskill.py",
        description="Bundle documentation from llms.txt into a Claude skill.",
        epilog="Example: llmskill.py https://docs.anthropic.com/llms.txt",
    )
    parser.add_argument("url", help="URL of llms.txt or the documentation site")
    target_url = parser.parse_args().url

    # Basic URL cleanup
    if not target_url.startswith('http'):
        target_url = 'https://' + target_url

    # Automatically append llms.txt if user just gave the root domain
    if not target_url.endswith('llms.txt'):
        if not target_url.endswith('/'):
            target_url += '/'
        target_url += 'llms.txt'
        print(f"ℹ️  Appended filename, targeting: {target_url}")

    llms_content = fetch_llms_txt(target_url)

    project_title, project_desc, links = parse_llms_txt(llms_content, target_url)
    safe_project_name = clean_filename(project_title)

    print(f"✅ Found project: {project_title}")
    print(f"📄 Description: {project_desc[:60]}...")
    print(f"🔗 Found {len(links)} documentation links.")

    # Create temp folder structure
    skill_dir = f"{safe_project_name}_skill"
    resources_dir = os.path.join(skill_dir, "resources")

    if os.path.exists(skill_dir):
        shutil.rmtree(skill_dir)
    os.makedirs(resources_dir)

    file_map = {}

    # Download resources
    print("\n⬇️  Downloading documentation...")
    for title, url in links:
        try:
            # Determine filename
            parsed_path = urlparse(url).path
            ext = os.path.splitext(parsed_path)[1]
            if not ext or len(ext) > 5:
                ext = ".md" # Default to markdown if unknown or weird

            # Create a concise filename
            filename = f"{clean_filename(title)[:50]}{ext}"
            save_path = os.path.join(resources_dir, filename)

            # Fetch content
            r = requests.get(url, timeout=10)
            if r.status_code == 200:
                content_type = r.headers.get('content-type', '').lower()

                # Write mode
                if 'text' in content_type or 'json' in content_type or ext in ['.md', '.txt', '.json']:
                    with open(save_path, 'w', encoding='utf-8') as f:
                        f.write(r.text)
                else:
                    with open(save_path, 'wb') as f:
                        f.write(r.content)

                file_map[title] = filename
                print(f"   ✓ {title} -> {filename}")
            else:
                print(f"   ❌ Failed to fetch {title} ({r.status_code})")
        except Exception as e:
            print(f"   ❌ Error processing {title}: {e}")

    if not file_map:
        print("\n❌ No resources were downloaded. Aborting skill creation.")
        shutil.rmtree(skill_dir)
        sys.exit(1)

    # Create SKILL.md
    print("\n📝 Generating SKILL.md...")
    skill_md_content = generate_skill_md(project_title, project_desc, file_map)
    with open(os.path.join(skill_dir, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(skill_md_content)

    # Zip it up
    zip_filename = f"{safe_project_name}_skill.zip"
    print(f"📦 Zipping to {zip_filename}...")

    with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(skill_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, skill_dir)
                zipf.write(file_path, arcname=arcname)

    # Cleanup temp directory
    shutil.rmtree(skill_dir)

    print(f"\n🎉 Done! Created {zip_filename}")
    print(f"👉 To use: Open Claude -> Settings -> Capabilities -> Add Skill -> Upload this zip.")

if __name__ == "__main__":
    main()