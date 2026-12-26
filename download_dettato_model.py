"""Prepare all four official Dettato stages for offline use."""

from src.utils.dettato_downloader import download_dettato_model

if __name__ == "__main__":
    print(f"Dettato ready: {download_dettato_model()}")
