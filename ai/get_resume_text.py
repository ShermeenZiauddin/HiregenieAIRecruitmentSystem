import fitz, os, re
from pdf2image import convert_from_path
import pytesseract
from PIL import Image
import docx

def get_text_from_pdf(pdf_path):
    text = ""
    try:
        doc = fitz.open(pdf_path)
        for page in doc:
            page_text = page.get_text()
            if not page_text.strip():  #page scanned
                pix = page.get_pixmap()
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text += pytesseract.image_to_string(img)
            else:
                text += page_text
    except Exception as e:
        print(f"Warning: Could not process {pdf_path}: {e}")
        try:
            images = convert_from_path(pdf_path)
            for img in images:
                text += pytesseract.image_to_string(img)
        except Exception as e2:
            print(f"Fallback OCR failed for {pdf_path}: {e2}")
    return text

def get_all_texts(dir_path, all_texts, all_docs_name, file_names=None):
    print("Message: Extracting text from selected resumes...\n")
    
    #determine which files to process
    if file_names:
        # Use a set for efficient lookup
        files_to_process = set(file_names)
    else:
        # Fallback: process all files in the directory
        files_to_process = set(os.listdir(dir_path)) 

    # 2. Iterate and process files
    for document in files_to_process:
        # Ensure the file exists in the directory
        if document not in os.listdir(dir_path):
            continue

        doc_path = os.path.join(dir_path, document)
        resume_text = ""

        # Handle PDF files
        if document.lower().endswith(".pdf"):
            resume_text = get_text_from_pdf(doc_path)
        
        elif document.lower().endswith(".docx"):
            resume_text = get_text_from_docx(doc_path)
        
        else:
            continue 

        # 3. Append extracted text
        if resume_text.strip():
            all_texts.append(resume_text)
            all_docs_name.append(document)

    print("Message: Text from selected resumes extracted successfully!\n")
    return all_texts, all_docs_name

def get_text_from_docx(docx_path):
    text = ""
    try:
        document = docx.Document(docx_path)
        for paragraph in document.paragraphs:
            text += paragraph.text + '\n'
    except Exception as e:
        print(f"Warning: Could not process DOCX {docx_path}: {e}")
    return text