import edge_tts
import requests
import json
import os
import subprocess
import asyncio

# Configuration
VOICE = os.getenv('PAYLOAD_VOICE', 'en-US-ChristopherNeural')

# Input from GitHub dispatch
script = os.getenv('PAYLOAD_SCRIPT')
title = os.getenv('PAYLOAD_TITLE')
image_prompts_str = os.getenv('PAYLOAD_PROMPTS')
image_prompts = json.loads(image_prompts_str) if image_prompts_str else []

# Generate audio with edge-tts
async def generate_audio(script_text):
    communicate = edge_tts.Communicate(script_text, voice=VOICE)
    await communicate.save('audio.mp3')

# Download image from Pollinations.ai
def get_image(prompt):
    resp = requests.get(f'https://pollinations.ai/api/v1/generate?prompt={prompt.replace(" ", "+")}')
    data = resp.json()
    return data['image_url']

# Main function to create video
def create_video(script_text, image_prompts):
    # Generate audio
    asyncio.run(generate_audio(script_text))
    # Download images
    for i, prompt in enumerate(image_prompts):
        url = get_image(prompt)
        img_data = requests.get(url).content
        with open(f'image_{i}.png', 'wb') as f:
            f.write(img_data)
    # Use ffmpeg to stitch images and audio into vertical video
    subprocess.run([
        'ffmpeg',
        '-framerate', '1',
        '-i', 'image_%d.png',
        '-i', 'audio.mp3',
        '-c:v', 'libx264',
        '-pix_fmt', 'yuv420p',
        '-shortest',
        'final_video.mp4'
    ])

# Entry point
if __name__ == '__main__':
    create_video(script, image_prompts)
