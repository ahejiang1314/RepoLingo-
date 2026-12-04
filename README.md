# RepoLingo-
RepoLingo is a GitHub repository translator, currently in its early prototype stage. It supports web page translation and desktop real-time translation, and its built-in language settings have not yet been configured.

markdown  
## 🚀 How to Run RepoLingo
Follow the steps below after you extract the project archive. Make sure you have Python installed on your machine first.

### Step 1: Navigate to the project folder
Open your terminal, then change directory into the `RepoLingo` folder.

### Step 2: Install all required dependencies
Run this command to install packages listed in `requirements.txt`:
```bash
pip install -r requirements.txt
 
 
Step 3-1: Start the web version
 
Execute the command below to launch the web service:
 
bash  
uvicorn app.main:app --host 127.0.0.1 --port 8765
 
 
Once it starts successfully, open your browser and go to:
 http://127.0.0.1:8765 
 
Step 3-2: Start the Windows desktop version
 
In the same terminal, run:
 
bash  
python desktop.py
 
 
The desktop application window will pop up after execution.
 
📌 Important Notes
 
This is the first usable prototype of RepoLingo. Many planned features are still unfinished. It is built only for end-to-end testing of the translation service for now.