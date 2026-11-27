import os
import sys
import tempfile
from io import BytesIO
import pymupdf
from PIL import Image

def process_single_pdf(input_pdf_path, header_image_path, output_pdf_path=None, remove_broken_icons=True):
    """
    Applies a transparent header image to Page 1 of the report,
    replacing/covering any broken top logo and matching the branded letterhead format.
    """
    if not os.path.exists(input_pdf_path):
        raise FileNotFoundError(f"Input PDF not found: {input_pdf_path}")
    if not os.path.exists(header_image_path):
        raise FileNotFoundError(f"Header image not found: {header_image_path}")

    if not output_pdf_path:
        base, ext = os.path.splitext(input_pdf_path)
        output_pdf_path = f"{base}_marked{ext}"

    # Open PDF
    doc = pymupdf.open(input_pdf_path)
    if len(doc) == 0:
        raise ValueError("PDF has no pages.")

    page = doc[0] # Page 1

    # 1. Remove tiny broken icons (e.g. 14x16 missing image indicator)
    if remove_broken_icons:
        for img_info in page.get_images():
            xref = img_info[0]
            w, h = img_info[2], img_info[3]
            # Broken icon on standard export is 14x16, let's remove any tiny icon <= 36x36 in the top region
            if w <= 36 and h <= 36:
                try:
                    page.delete_image(xref)
                except Exception:
                    pass

    # 2. Process Header Image
    with Image.open(header_image_path) as raw_img:
        # Convert to RGBA if not already
        if raw_img.mode != 'RGBA':
            img_rgba = raw_img.convert('RGBA')
        else:
            img_rgba = raw_img

        # Check non-transparent bounding box
        bbox = img_rgba.getbbox()
        if not bbox:
            raise ValueError("Header image is completely transparent!")

        # Crop to the actual header content if it's placed inside a full-page canvas
        # (e.g. A4 letterhead with transparent middle/bottom)
        cropped_header = img_rgba.crop(bbox)

        # Convert cropped image to PNG bytes for insertion
        buf = BytesIO()
        cropped_header.save(buf, format='PNG')
        img_bytes = buf.getvalue()

        # Calculate placement
        page_width = page.rect.width
        bw, bh = cropped_header.size
        target_height = page_width * (bh / bw)

        # Place edge-to-edge at top of page 1
        header_rect = pymupdf.Rect(0, 0, page_width, target_height)
        page.insert_image(header_rect, stream=img_bytes, overlay=True)

    # Save output PDF
    doc.save(output_pdf_path, garbage=4, deflate=True)
    doc.close()
    return output_pdf_path

def batch_process(input_dir, header_image_path, output_dir=None):
    if not output_dir:
        output_dir = os.path.join(input_dir, "marked_reports")
    os.makedirs(output_dir, exist_ok=True)

    pdf_files = [f for f in os.listdir(input_dir) if f.lower().endswith(".pdf") and not f.endswith("_marked.pdf")]
    results = []
    for f in pdf_files:
        in_path = os.path.join(input_dir, f)
        out_path = os.path.join(output_dir, f)
        try:
            res = process_single_pdf(in_path, header_image_path, out_path)
            results.append((f, True, res))
        except Exception as e:
            results.append((f, False, str(e)))
    return results

def launch_gui():
    import customtkinter as ctk
    from tkinter import filedialog, messagebox

    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    root = ctk.CTk()
    root.title("Foot Insole Report Marker - MPC Global")
    root.geometry("680x560")
    root.resizable(False, False)

    # State variables
    pdf_path_var = ctk.StringVar()
    header_path_var = ctk.StringVar()
    output_path_var = ctk.StringVar()
    status_var = ctk.StringVar(value="Ready. Select files to proceed.")

    # Auto-detect default letterhead if available in workspace or Downloads
    possible_headers = [
        os.path.join(os.path.dirname(__file__), "MPC Latter head (1) (1).png"),
        os.path.join(os.path.dirname(__file__), "default_letterhead.png"),
        r"C:\Users\DELL\Downloads\MPC Latter head (1) (1).png",
        r"C:\Users\DELL\Downloads\MPC Latter head.png"
    ]
    for ph in possible_headers:
        if os.path.exists(ph):
            header_path_var.set(ph)
            break

    # Title Banner
    title_frame = ctk.CTkFrame(root, corner_radius=10, fg_color="#1a365d")
    title_frame.pack(fill="x", padx=20, pady=(20, 10))
    ctk.CTkLabel(
        title_frame,
        text="Foot Insole Report Marker",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color="#ffffff"
    ).pack(pady=(12, 2))
    ctk.CTkLabel(
        title_frame,
        text="Automatically stamp clinic header banner & remove broken logos",
        font=ctk.CTkFont(size=12),
        text_color="#cbd5e1"
    ).pack(pady=(0, 12))

    main_frame = ctk.CTkFrame(root, corner_radius=10)
    main_frame.pack(fill="both", expand=True, padx=20, pady=10)

    # 1. Input PDF
    ctk.CTkLabel(main_frame, text="Select Report PDF:", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(15, 2))
    pdf_box = ctk.CTkFrame(main_frame, fg_color="transparent")
    pdf_box.pack(fill="x", padx=20, pady=2)
    ctk.CTkEntry(pdf_box, textvariable=pdf_path_var, width=480).pack(side="left", padx=(0, 10))
    def browse_pdf():
        p = filedialog.askopenfilename(filetypes=[("PDF Files", "*.pdf")])
        if p:
            pdf_path_var.set(p)
            if not output_path_var.get():
                base, ext = os.path.splitext(p)
                output_path_var.set(f"{base}_marked{ext}")
    ctk.CTkButton(pdf_box, text="Browse", width=110, command=browse_pdf).pack(side="right")

    # 2. Transparent Header Image
    ctk.CTkLabel(main_frame, text="Transparent Header Image (PNG):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(12, 2))
    header_box = ctk.CTkFrame(main_frame, fg_color="transparent")
    header_box.pack(fill="x", padx=20, pady=2)
    ctk.CTkEntry(header_box, textvariable=header_path_var, width=480).pack(side="left", padx=(0, 10))
    def browse_header():
        p = filedialog.askopenfilename(filetypes=[("Image Files", "*.png;*.webp;*.jpg;*.jpeg")])
        if p:
            header_path_var.set(p)
    ctk.CTkButton(header_box, text="Browse", width=110, command=browse_header).pack(side="right")

    # 3. Output PDF Name / Location
    ctk.CTkLabel(main_frame, text="Output Name / Save Location (You will also be prompted before saving):", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20, pady=(12, 2))
    out_box = ctk.CTkFrame(main_frame, fg_color="transparent")
    out_box.pack(fill="x", padx=20, pady=2)
    ctk.CTkEntry(out_box, textvariable=output_path_var, width=480).pack(side="left", padx=(0, 10))
    def browse_output():
        initial_name = output_path_var.get().strip() or "Branded_Report.pdf"
        p = filedialog.asksaveasfilename(
            title="Specify Output PDF Name",
            initialfile=os.path.basename(initial_name),
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")]
        )
        if p:
            output_path_var.set(p)
    ctk.CTkButton(out_box, text="Change Name", width=110, command=browse_output).pack(side="right")

    # Status Label
    status_lbl = ctk.CTkLabel(main_frame, textvariable=status_var, text_color="#2b6cb0", font=ctk.CTkFont(size=12, slant="italic"))
    status_lbl.pack(pady=(15, 5))

    # Action Buttons
    btn_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
    btn_frame.pack(fill="x", padx=20, pady=10)

    def do_process():
        in_pdf = pdf_path_var.get().strip()
        header_img = header_path_var.get().strip()

        if not in_pdf:
            messagebox.showwarning("Missing Input", "Please select an input PDF report.")
            return
        if not header_img:
            messagebox.showwarning("Missing Header", "Please select a header image.")
            return

        # Determine suggested filename and directory
        default_dir = os.path.dirname(in_pdf) or os.getcwd()
        base_name, _ = os.path.splitext(os.path.basename(in_pdf))
        current_out = output_path_var.get().strip()

        if current_out:
            suggested_name = os.path.basename(current_out)
            if os.path.dirname(current_out):
                default_dir = os.path.dirname(current_out)
        else:
            suggested_name = f"{base_name} (Branded Report).pdf"

        # Ask user to confirm or change the name before saving
        chosen_path = filedialog.asksaveasfilename(
            title="Save Branded Report - Choose Name and Location",
            initialdir=default_dir,
            initialfile=suggested_name,
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")]
        )

        # If user cancels the Save dialog
        if not chosen_path:
            status_var.set("Cancelled. File was not saved.")
            return

        output_path_var.set(chosen_path)

        try:
            status_var.set("Processing and saving report...")
            root.update()
            final_out = process_single_pdf(in_pdf, header_img, chosen_path)
            status_var.set(f"Saved: {os.path.basename(final_out)}")
            messagebox.showinfo("Success", f"Branded report saved successfully!\n\nSaved as:\n{final_out}")
            os.startfile(final_out)
        except Exception as e:
            status_var.set(f"Error: {str(e)}")
            messagebox.showerror("Error", f"Failed to generate report:\n{str(e)}")

    ctk.CTkButton(
        btn_frame,
        text="✨ Generate Branded Report",
        font=ctk.CTkFont(size=15, weight="bold"),
        height=42,
        fg_color="#0d9488",
        hover_color="#0f766e",
        command=do_process
    ).pack(fill="x")

    root.mainloop()

if __name__ == "__main__":
    if len(sys.argv) == 1:
        launch_gui()
    elif "--gui" in sys.argv:
        launch_gui()
    else:
        import argparse
        parser = argparse.ArgumentParser(description="Foot Insole Report Marker")
        parser.add_argument("--input", "-i", required=True, help="Input PDF file or folder")
        parser.add_argument("--header", "-H", required=True, help="Header image file")
        parser.add_argument("--output", "-o", default=None, help="Output PDF file or folder")
        parser.add_argument("--batch", action="store_true", help="Batch process folder")
        args = parser.parse_args()

        if args.batch or os.path.isdir(args.input):
            res = batch_process(args.input, args.header, args.output)
            print(f"Processed {len(res)} files:")
            for name, success, msg in res:
                status = "OK" if success else "FAILED"
                print(f"  [{status}] {name} -> {msg}")
        else:
            out_target = args.output
            if not out_target and sys.stdin.isatty():
                base_name, _ = os.path.splitext(os.path.basename(args.input))
                default_name = f"{base_name} (Branded Report).pdf"
                user_choice = input(f"Enter output PDF filename [default: {default_name}]: ").strip()
                if user_choice:
                    out_target = user_choice if os.path.dirname(user_choice) else os.path.join(os.path.dirname(args.input) or ".", user_choice)
                else:
                    out_target = os.path.join(os.path.dirname(args.input) or ".", default_name)
            out = process_single_pdf(args.input, args.header, out_target)
            print(f"Branded PDF generated: {out}")
