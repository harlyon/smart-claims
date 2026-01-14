import cv2
import pytesseract
import re

def preprocess_image(image_path):
    """
    Loads image, converts to grayscale and applies thresholding
    to make text pop against the background.
    """
    # 1. Read image
    img = cv2.imread(image_path)

    if img is None:
        raise FileNotFoundError(f"Could not open image: {image_path}")

    # 2. Convert to grayscale (removes color noise)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 3. Apply thresholding (binarization)
    _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)

    return thresh

def extract_invoice_data(image_path):
    print(f"Processing: {image_path}...")

    # Preprocess
    clean_img = preprocess_image(image_path)

    # Run OCR
    raw_text = pytesseract.image_to_string(clean_img, config='--psm 6')

    print("\n--- RAW OCR OUTPUT ---")
    print(raw_text)
    print("----------------------\n")

    # Parse Data using Regex
    data = {
        "clinic_name": None,
        "date": None,
        "total_amount": None,
        "diagnosis": "Unknown",
        "line_items": []
    }

    # 1. Extract Date
    date_patterns = [
        r'Date:\s*(\w+ \d{1,2}, \d{4})',        # Date: January 10, 2026
        r'Receipt date\s*(\d{2}-\d{2}-\d{4})'   # Receipt date 11-04-2025
    ]
    for pattern in date_patterns:
        date_match = re.search(pattern, raw_text, re.IGNORECASE)
        if date_match:
            data["date"] = date_match.group(1)
            break

    # 2. Extract Total Amount
    amount_patterns = [
        r'Total Due:\s*\|?\s*\$?\s*([\d\.]+)',
        r'Total \(USD\)\s*\$([\d\.]+)',
        r'Total Due\s*[\$\£\€]?\s*([\d\.]+)',
        r'Total\s*[\$\£\€]?\s*([\d\.]+)'
    ]
    for pattern in amount_patterns:
        amount_match = re.search(pattern, raw_text, re.IGNORECASE)
        if amount_match:
            data["total_amount"] = float(amount_match.group(1))
            break

    # 3. Extract Clinic Name (First non-empty line)
    lines = raw_text.strip().split('\n')
    if lines:
        data["clinic_name"] = lines[0]

    # --- NEW SECTION: EXTRACT DIAGNOSIS & PRICES ---
    print("--- Scanning for Line Items ---")

    # List of patterns to try for different line item formats
    item_patterns = [
        # Format: Description $Price| $Total (vet receipt format)
        r'([^$]+?)\$(\d+\.\d+)\s*\|?\s*\$(\d+\.\d+)',
        # Format: 1 Item Name 25.00 $25.00
        r'(\d+)\.?\s+([^0-9$]+?)\s*([\d\.]+)[^$]*\$([\d\.]+)',
        # Format: 1 Nail trimming 20.00 20.00 (no dollar sign before second price)
        r'(\d+)\.?\s+([^0-9$]+?)\s*([\d\.]+)\s+([\d\.]+)'
    ]

    max_price = 0.0

    for line in lines:
        match = None
        for pattern in item_patterns:
            match = re.search(pattern, line)
            if match:
                break

        if match:
            # Check which pattern matched and extract accordingly
            if len(match.groups()) == 3:  # Vet receipt format
                description = match.group(1).strip()
                unit_price = float(match.group(2))
                total_price = float(match.group(3))
                quantity = 1  # Default quantity for vet receipt format
            else:  # Other formats
                quantity = int(match.group(1))
                description = match.group(2).strip()
                unit_price = float(match.group(3))
                total_price = float(match.group(4))

            # Clean up the description (remove any trailing non-alphanumeric characters)
            description = re.sub(r'[^\w\s-]+$', '', description).strip()

            try:
                # Add to our list
                item = {
                    "description": description,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "total_price": total_price
                }
                data["line_items"].append(item)
                print(f"Found Item: {description} | Qty: {quantity} | Unit: ${unit_price} | Total: ${total_price}")

                # Logic: The most expensive item is likely the primary diagnosis for the model
                if total_price > max_price:
                    max_price = total_price
                    data["diagnosis"] = description
            except ValueError:
                # Try alternative pattern if the first one fails
                alt_match = re.search(r'(\d+)\.?\s+([^0-9$]+?)\s*\$?([\d\.]+)', line)
                if alt_match:
                    description = alt_match.group(2).strip()
                    description = re.sub(r'[^\w\s-]+$', '', description).strip()
                    try:
                        total_price = float(alt_match.group(3))
                        unit_price = total_price  # Assume unit price same as total if only one price found
                    except ValueError:
                        continue
                else:
                    continue  # Skip if prices aren't valid numbers

            # Add to our list
            item = {
                "description": description,
                "quantity": quantity,
                "unit_price": unit_price,
                "total_price": total_price
            }
            data["line_items"].append(item)
            print(f"Found Item: {description} | Qty: {quantity} | Unit: ${unit_price} | Total: ${total_price}")

            # Logic: The most expensive item is likely the primary diagnosis for the model
            if total_price > max_price:
                max_price = total_price
                data["diagnosis"] = description

    return data

# --- EXECUTE ---
if __name__ == "__main__":
    # Ensure this filename matches what you saved on your computer
    result = extract_invoice_data("sample_invoice_image.png")

    print("\n--- FINAL EXTRACTED DATA ---")
    print(result)