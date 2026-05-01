import os
import cv2
import numpy as np
import glob
import logging

logger = logging.getLogger(__name__)

def compute_and_save_average_cdf(dataset_path: str, save_path: str):
    """
    Computes the average cumulative distribution function (CDF) across all images in a dataset
    and saves it to a numpy file.
    """
    image_paths = glob.glob(os.path.join(dataset_path, '*.[jp][pn]*'))
    if not image_paths:
        logger.error(f"No images found in {dataset_path}")
        return False

    avg_cdf = np.zeros((3, 256), dtype=np.float64) # 3 channels (B, G, R)
    count = 0

    logger.info(f"Computing average CDF from {len(image_paths)} images...")
    
    for img_path in image_paths:
        img = cv2.imread(img_path)
        if img is None:
            continue
            
        for c in range(3):
            hist, _ = np.histogram(img[:, :, c].flatten(), 256, [0, 256])
            cdf = hist.cumsum()
            cdf_normalized = cdf / cdf.max()
            avg_cdf[c] += cdf_normalized
            
        count += 1
        
        if count % 100 == 0:
            logger.info(f"Processed {count}/{len(image_paths)} images")

    if count > 0:
        avg_cdf /= count
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        np.save(save_path, avg_cdf)
        logger.info(f"Successfully saved average CDF to {save_path}")
        return True
    return False

# Cache the loaded CDF in memory to avoid reloading on every request
_cached_avg_cdf = None

def apply_histogram_matching(image_bytes: bytes, cdf_path: str = "model/average_cdf.npy") -> bytes:
    """
    Applies histogram matching to an incoming image using a precomputed average CDF.
    """
    global _cached_avg_cdf
    
    if not os.path.exists(cdf_path):
        logger.warning(f"Average CDF file {cdf_path} not found. Skipping histogram matching.")
        return image_bytes

    if _cached_avg_cdf is None:
        try:
            _cached_avg_cdf = np.load(cdf_path)
        except Exception as e:
            logger.error(f"Failed to load average CDF: {e}")
            return image_bytes

    try:
        # Decode image
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return image_bytes

        matched_img = np.zeros_like(img)
        
        for c in range(3):
            # Compute CDF of source image
            src_hist, _ = np.histogram(img[:, :, c].flatten(), 256, [0, 256])
            src_cdf = src_hist.cumsum()
            src_cdf_normalized = src_cdf / src_cdf.max()
            
            # Create LUT
            lut = np.zeros(256, dtype=np.uint8)
            for src_val in range(256):
                # Find the closest value in average CDF
                idx = np.abs(_cached_avg_cdf[c] - src_cdf_normalized[src_val]).argmin()
                lut[src_val] = idx
                
            matched_img[:, :, c] = cv2.LUT(img[:, :, c], lut)
            
        # Encode image back to bytes
        success, encoded_img = cv2.imencode(".png", matched_img)
        if success:
            return encoded_img.tobytes()
            
    except Exception as e:
        logger.error(f"Error during histogram matching: {e}")
        
    # Return original on failure
    return image_bytes

if __name__ == "__main__":
    # If run as a script, compute and save the CDF
    import sys
    logging.basicConfig(level=logging.INFO)
    dataset_dir = sys.argv[1] if len(sys.argv) > 1 else '/Users/sameepsachingarud/Spine Datasets/datasetลงหน้าเว็บ/LA_JPG'
    save_file = sys.argv[2] if len(sys.argv) > 2 else 'model/average_cdf.npy'
    
    # Ensure relative to backend dir if running inside backend
    if not os.path.isabs(save_file) and os.path.exists("main.py"):
        pass # Already in backend
    elif not os.path.isabs(save_file):
        save_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), save_file)
        
    compute_and_save_average_cdf(dataset_dir, save_file)
