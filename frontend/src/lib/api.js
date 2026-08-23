const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

export async function verifyCertificate(file, docType = "sslc") {
  const formData = new FormData();
  formData.append("file", file);
  const endpoint = `${API_BASE_URL}/api/academic/${docType.toLowerCase()}`;
  const response = await fetch(endpoint, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(`Failed (${response.status})`);
  return response.json();
}

export async function downloadReport(results) {
  const response = await fetch(`${import.meta.env.VITE_API_BASE_URL}/api/report`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(results),
  });
  if (!response.ok) throw new Error("Report generation failed");
  return response.blob();
}
