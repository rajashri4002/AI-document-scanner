import { useEffect, useRef, useState } from "react";
import axios from "axios";
import "./App.css";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:8000";

function App() {
  const [file, setFile] = useState(null);
  const [originalPreview, setOriginalPreview] = useState(null);
  const [processedUrl, setProcessedUrl] = useState(null);
  const [files, setFiles] = useState([]);
  const [loadingFiles, setLoadingFiles] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [documentDetails, setDocumentDetails] = useState("");
  const [uploading, setUploading] = useState(false);

  const [formData, setFormData] = useState({
    documentType: "",
    name: "",
    dob: "",
    gender: "",
    address: "",
    documentNumber: "",
  });

  const previewUrlRef = useRef(null);

  const isPdf =
    file?.type === "application/pdf" ||
    file?.name?.toLowerCase().endsWith(".pdf");

  useEffect(() => {
    fetchFiles();

    return () => {
      if (previewUrlRef.current) {
        URL.revokeObjectURL(previewUrlRef.current);
      }
    };
  }, []);

  const fetchFiles = async () => {
    setLoadingFiles(true);

    try {
      const response = await axios.get(`${BACKEND_URL}/files`);
      setFiles(response.data ?? []);
    } catch (error) {
      console.error(error);
      setErrorMessage(
        "Unable to load uploaded files. Check that the backend is running."
      );
    } finally {
      setLoadingFiles(false);
    }
  };

  const handleFileChange = (event) => {
    const selectedFile = event.target.files[0];

    if (!selectedFile) return;

    console.log("Selected File:", selectedFile);
    console.log("Name:", selectedFile.name);
    console.log("Size:", selectedFile.size);
    console.log("Type:", selectedFile.type);

    if (previewUrlRef.current) {
      URL.revokeObjectURL(previewUrlRef.current);
    }

    const previewUrl = URL.createObjectURL(selectedFile);

    previewUrlRef.current = previewUrl;

    setFile(selectedFile);
    setOriginalPreview(previewUrl);
    setProcessedUrl(null);
    setErrorMessage("");

    // Clear old form data when selecting a new document
    setFormData({
      documentType: "",
      name: "",
      dob: "",
      gender: "",
      address: "",
      documentNumber: "",
    });

    setDocumentDetails("");
  };

  const handleUpload = async () => {
    if (!file) {
      alert("Please select a document first.");
      return;
    }

    const uploadFormData = new FormData();
    uploadFormData.append("file", file);

    setUploading(true);
    setErrorMessage("");

    try {
      const response = await axios.post(
        `${BACKEND_URL}/upload`,
        uploadFormData
      );

      console.log("========== BACKEND RESPONSE ==========");
      console.log(response.data);

      const details = response.data.parsed_details || {};

      console.log("========== PARSED DETAILS ==========");
      console.log(details);

      console.log("NAME:", details["Name"]);
      console.log("ADDRESS:", details["Address"]);

      // Processed image
      setProcessedUrl(
        response.data.processed_url
          ? `${BACKEND_URL}${response.data.processed_url}`
          : null
      );

      // OCR text
      setDocumentDetails(
        response.data.details_text ||
          response.data.extracted_text ||
          ""
      );

      // Auto-filled form
      setFormData({
        documentType: details["Document Type"]?.trim() || "",
        name: details["Name"]?.trim() || "",
        dob: details["DOB"]?.trim() || "",
        gender: details["Gender"]?.trim() || "",
        address: details["Address"]?.trim() || "",
        documentNumber:
          details["Aadhaar Number"]?.trim() ||
          details["PAN Number"]?.trim() ||
          details["License Number"]?.trim() ||
          "",
      });

      alert(response.data.message || "Document uploaded successfully.");

      await fetchFiles();
    } catch (error) {
      console.error("UPLOAD ERROR:", error);

      const serverMessage =
        error.response?.data?.detail ||
        error.response?.data?.message ||
        error.message;

      setErrorMessage(
        serverMessage
          ? `Upload Failed: ${serverMessage}`
          : "Upload Failed: check server or network."
      );
    } finally {
      setUploading(false);
    }
  };

  const loadDocumentDetails = (text, detailsText) => {
    setDocumentDetails(detailsText || text || "");
  };

  const updateFormData = (field, value) => {
    setFormData((previous) => ({
      ...previous,
      [field]: value,
    }));
  };

  return (
    <div className="app-container">

      {/* HEADER */}
      <header className="header">
        <div className="header-content">
          <div>
            <h1>AI Document Scanner</h1>
            <p>
              Upload your document and automatically extract important details
              using AI-powered OCR.
            </p>
          </div>
        </div>
      </header>


      {/* MAIN CONTENT */}
      <main className="main-content">

        {/* UPLOAD SECTION */}
        <section className="card upload-card">
          <div className="section-title">
            <h2>Upload Document</h2>
            <p>
              Supported formats: JPG, JPEG, PNG and PDF
            </p>
          </div>

          <div className="upload-area">

            <label
              htmlFor="document-upload"
              className="file-button"
            >
              {file ? file.name : "Choose File"}
            </label>

            <input
              id="document-upload"
              type="file"
              accept="image/*,.pdf"
              onChange={handleFileChange}
              hidden
            />

            {file && (
              <div className="selected-file">
                <span>Selected:</span>
                <strong>{file.name}</strong>
              </div>
            )}

            <div className="upload-actions">

              <button
                className="primary-button"
                onClick={handleUpload}
                disabled={uploading}
              >
                {uploading ? "Processing..." : "Upload Document"}
              </button>

              <button
                className="secondary-button"
                onClick={fetchFiles}
                disabled={loadingFiles}
              >
                {loadingFiles ? "Refreshing..." : "Refresh Uploads"}
              </button>

            </div>

          </div>

          {errorMessage && (
            <div className="error-message">
              {errorMessage}
            </div>
          )}
        </section>


        {/* PREVIEW SECTION */}
        {(originalPreview || processedUrl) && (
          <section className="card">

            <div className="section-title">
              <h2>Document Preview</h2>
              <p>Original and processed document preview</p>
            </div>

            <div className="preview-grid">

              {/* ORIGINAL */}
              {originalPreview && (
                <div className="preview-card">

                  <div className="preview-header">
                    <h3>Original Document</h3>
                  </div>

                  <div className="preview-content">

                    {isPdf ? (
                      <div className="pdf-preview">
                        <div className="pdf-icon">PDF</div>

                        <p>
                          PDF document selected
                        </p>

                        <a
                          href={originalPreview}
                          target="_blank"
                          rel="noreferrer"
                          className="view-button"
                        >
                          Open PDF
                        </a>
                      </div>
                    ) : (
                      <img
                        src={originalPreview}
                        alt="Original document"
                        className="document-image"
                      />
                    )}

                  </div>

                </div>
              )}


              {/* PROCESSED */}
              {processedUrl && (
                <div className="preview-card">

                  <div className="preview-header">
                    <h3>Processed Document</h3>
                  </div>

                  <div className="preview-content">

                    <img
                      src={processedUrl}
                      alt="Processed document"
                      className="document-image"
                    />

                  </div>

                </div>
              )}

            </div>
          </section>
        )}


        {/* OCR SECTION */}
        <section className="card">

          <div className="section-title">
            <h2>Document OCR Details</h2>
            <p>
              Extracted text and document information
            </p>
          </div>

          <textarea
            className="ocr-textarea"
            value={documentDetails}
            onChange={(event) =>
              setDocumentDetails(event.target.value)
            }
            placeholder="OCR results will appear here after uploading a document..."
            rows={10}
          />

        </section>


        {/* AUTO FILLED FORM */}
        <section className="card auto-filled-card">

          <div className="section-title">
            <h2>Auto Filled Form</h2>
            <p>
              Information detected from your document
            </p>
          </div>

          <div className="form-grid">

            {/* DOCUMENT TYPE */}
            <div className="form-group">

              <label>
                Document Type
              </label>

              <input
                type="text"
                value={formData.documentType}
                onChange={(e) =>
                  updateFormData(
                    "documentType",
                    e.target.value
                  )
                }
                placeholder="Document type"
              />

            </div>


            {/* NAME */}
            <div className="form-group">

              <label>
                Name
              </label>

              <input
                type="text"
                value={formData.name}
                onChange={(e) =>
                  updateFormData(
                    "name",
                    e.target.value
                  )
                }
                placeholder="Full name"
              />

            </div>


            {/* DOB */}
            <div className="form-group">

              <label>
                Date of Birth
              </label>

              <input
                type="text"
                value={formData.dob}
                onChange={(e) =>
                  updateFormData(
                    "dob",
                    e.target.value
                  )
                }
                placeholder="DD/MM/YYYY"
              />

            </div>


            {/* GENDER */}
            <div className="form-group">

              <label>
                Gender
              </label>

              <input
                type="text"
                value={formData.gender}
                onChange={(e) =>
                  updateFormData(
                    "gender",
                    e.target.value
                  )
                }
                placeholder="Gender"
              />

            </div>


            {/* DOCUMENT NUMBER */}
            <div className="form-group">

              <label>
                Document Number
              </label>

              <input
                type="text"
                value={formData.documentNumber}
                onChange={(e) =>
                  updateFormData(
                    "documentNumber",
                    e.target.value
                  )
                }
                placeholder="Document number"
              />

            </div>


            {/* ADDRESS */}
            <div className="form-group full-width">

              <label>
                Address
              </label>

              <textarea
                value={formData.address}
                onChange={(e) =>
                  updateFormData(
                    "address",
                    e.target.value
                  )
                }
                placeholder="Address"
                rows={4}
              />

            </div>

          </div>

        </section>


        {/* UPLOADED DOCUMENTS */}
        <section className="card">

          <div className="section-title">
            <h2>Uploaded Documents</h2>
            <p>
              Previously uploaded documents
            </p>
          </div>

          {loadingFiles ? (
            <div className="empty-state">
              Loading uploaded files...
            </div>
          ) : files.length === 0 ? (
            <div className="empty-state">
              No uploaded documents yet.
            </div>
          ) : (

            <div className="documents-list">

              {Array.isArray(files) &&
                files.map((item) => (

                  <div
                    className="document-item"
                    key={
                      item.id ??
                      item.stored_filename
                    }
                  >

                    <div className="document-info">

                      <h3>
                        {item.filename ??
                          "Unnamed file"}
                      </h3>

                      <span className="file-type">
                        {(
                          item.file_type ??
                          "unknown"
                        ).toUpperCase()}
                      </span>

                    </div>

                    <div className="upload-time">

                      Uploaded:{" "}
                      {item.upload_time
                        ? new Date(
                            item.upload_time
                          ).toLocaleString()
                        : "Unknown"}

                    </div>


                    <div className="document-actions">

                      <a
                        href={`${BACKEND_URL}${
                          item.original_url ?? ""
                        }`}
                        target="_blank"
                        rel="noreferrer"
                        className="link-button"
                      >
                        View Original
                      </a>


                      {item.processed_url ? (
                        <a
                          href={`${BACKEND_URL}${item.processed_url}`}
                          target="_blank"
                          rel="noreferrer"
                          className="link-button"
                        >
                          View Processed
                        </a>
                      ) : (
                        <span className="unavailable">
                          Processed unavailable
                        </span>
                      )}


                      <button
                        type="button"
                        className="ocr-button"
                        onClick={() =>
                          loadDocumentDetails(
                            item.extracted_text,
                            item.details_text
                          )
                        }
                      >
                        Load OCR Details
                      </button>

                    </div>


                    {item.extracted_text ? (

                      <div className="ocr-preview">

                        <strong>
                          OCR Preview:
                        </strong>{" "}

                        {item.extracted_text.length >
                        180
                          ? `${item.extracted_text.slice(
                              0,
                              180
                            )}...`
                          : item.extracted_text}

                      </div>

                    ) : (

                      <div className="no-ocr">
                        No OCR text available for
                        this upload.
                      </div>

                    )}

                  </div>

                ))}

            </div>

          )}

        </section>

      </main>


      {/* FOOTER */}
      <footer className="footer">
        <p>
          AI Document Scanner • OCR Powered Document Processing
        </p>
      </footer>

    </div>
  );
}

export default App;
