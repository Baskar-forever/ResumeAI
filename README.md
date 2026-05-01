# ResumeAI 🚀

An AI-powered web application that helps you create, tailor, and generate professional resumes. Built with a modern FastAPI backend and a responsive React frontend, ResumeAI leverages advanced AI to optimize your resume content and Playwright for pixel-perfect PDF generation.

## ✨ Features

- **AI Resume Tailoring:** Automatically optimize your resume content to match specific job descriptions using Azure OpenAI.
- **Multiple Templates:** Choose from beautifully crafted templates (Modern, Classic, Developer) to suit your industry.
- **High-Fidelity PDF Generation:** Uses Playwright to render your resume perfectly, ensuring the downloaded PDF looks exactly like the web preview.
- **Modern User Interface:** A sleek, responsive, and dynamic frontend built with React and Vite.
- **FastAPI Backend:** High-performance asynchronous backend for handling PDF processing and AI requests.

## 🛠️ Technology Stack

### Backend
- **Python 3.10+**
- **FastAPI** for the REST API
- **Playwright** for rendering and generating PDFs from HTML
- **Azure OpenAI** for intelligent resume content generation
- **Jinja2** for HTML template rendering

### Frontend
- **React 18** with **TypeScript**
- **Vite** for fast building and development
- **Vanilla CSS** for flexible, modern styling

## 🚀 Getting Started

### Prerequisites
- Node.js (v18+)
- Python (3.10+)
- Azure OpenAI API key

### 1. Clone the repository
```bash
git clone https://github.com/Baskar-forever/ResumeAI.git
cd ResumeAI
```

### 2. Backend Setup
Navigate to the backend directory and set up your virtual environment:

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows use `venv\Scripts\activate`
pip install -r requirements.txt
playwright install chromium
```

Set up your environment variables:
Create a `.env` file in the `backend` directory and add your keys:
```env
AZURE_OPENAI_API_KEY=your_api_key_here
AZURE_OPENAI_ENDPOINT=your_endpoint_here
```

Start the backend server:
```bash
uvicorn main:app --reload
```

### 3. Frontend Setup
Open a new terminal, navigate to the frontend directory, and install dependencies:

```bash
cd frontend
npm install
```

Start the Vite development server:
```bash
npm run dev
```

### 4. Open the App
Visit `http://localhost:5173` in your browser to start building your resume!

## 📝 License
This project is open-source and available under the [MIT License](LICENSE).
