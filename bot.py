
import discord
from discord import app_commands
import os
import zipfile
import uuid
import subprocess
import shutil
import requests

TOKEN = "TOKEN"  # Replace this with your actual bot token

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


@client.event
async def on_ready():
    await tree.sync()
    print(f'✅ Logged in as {client.user}')


@tree.command(name="addkey", description="Add your CFX server key to load grants")
async def addkey_command(interaction: discord.Interaction, key: str):
    await interaction.response.send_message("🔑 Loading key and retrieving grants...", ephemeral=True)

    try:
        result = subprocess.run(['python', 'escrow.py', '-s', '-k', key], capture_output=True, text=True)
        output = result.stdout + result.stderr

        if "Retrieved" in output:
            await interaction.followup.send("✅ Key loaded and grants fetched successfully!")
        elif "No new IDs found" in output:
            await interaction.followup.send("⚠️ Key already loaded or no new resources found.")
        else:
            await interaction.followup.send(f"⚠️ Output:\n```{output}```")
    except Exception as e:
        await interaction.followup.send(f"❌ Error occurred while loading key:\n```{e}```")


def upload_to_tmpfiles(file_path):
    url = 'https://tmpfiles.org/api/v1/upload'
    with open(file_path, 'rb') as f:
        files = {'file': f}
        response = requests.post(url, files=files)

    if response.status_code == 200:
        result = response.json()
        return result.get("data", {}).get("url")
    else:
        raise Exception(f"Upload failed. Status: {response.status_code}, Response: {response.text}")


@tree.command(name="decrypt", description="Decrypt an uploaded .zip or from a URL")
@app_commands.describe(
    url="Direct URL to a .zip file (optional)",
    file="Attach a .zip file (optional)"
)
async def decrypt_command(
    interaction: discord.Interaction,
    url: str = None,
    file: discord.Attachment = None
):
    await interaction.response.send_message("🔍 Processing request...", ephemeral=True)

    if not file and not url:
        await interaction.followup.send("❌ Please provide either a `.zip` attachment or a direct URL.")
        return

    # Setup temp working directories
    task_id = str(uuid.uuid4())
    temp_dir = f"./temp/{task_id}"
    os.makedirs(temp_dir, exist_ok=True)

    zip_path = os.path.join(temp_dir, "input.zip")
    assets_dir = "./assets"
    out_dir = "./out"

    shutil.rmtree(assets_dir, ignore_errors=True)
    shutil.rmtree(out_dir, ignore_errors=True)

    try:
        if file:
            if not file.filename.endswith(".zip"):
                await interaction.followup.send("❌ Uploaded file must be a `.zip`.")
                return
            await file.save(zip_path)
        else:
            if not url.endswith(".zip"):
                await interaction.followup.send("❌ URL must point to a `.zip` file.")
                return
            r = requests.get(url)
            if r.status_code != 200:
                await interaction.followup.send(f"❌ Failed to download file from URL. Status: {r.status_code}")
                return
            with open(zip_path, "wb") as f:
                f.write(r.content)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(assets_dir)
        result = subprocess.run(['python', 'auto.py'], capture_output=True, text=True)
        output = result.stdout + result.stderr
        if not os.path.exists(out_dir) or not any(os.scandir(out_dir)):
            await interaction.followup.send(f"❌ Decryption failed or no output generated.\n```{output}```")
            return
        decrypted_zip = os.path.join(temp_dir, "decrypted.zip")
        with zipfile.ZipFile(decrypted_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(out_dir):
                for file_name in files:
                    file_path = os.path.join(root, file_name)
                    arcname = os.path.relpath(file_path, out_dir)
                    zipf.write(file_path, arcname)
        tmpfile_url = upload_to_tmpfiles(decrypted_zip)
        await interaction.followup.send(f"✅ Decryption complete!\n🔗 Download here: {tmpfile_url}")

    except Exception as e:
        await interaction.followup.send(f"❌ Unexpected error occurred:\n```{e}```")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        shutil.rmtree(assets_dir, ignore_errors=True)
        shutil.rmtree(out_dir, ignore_errors=True)


if __name__ == "__main__":
    client.run(TOKEN)
