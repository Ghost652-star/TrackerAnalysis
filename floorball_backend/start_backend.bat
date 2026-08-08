@echo off
rem Start backend with venv (paddlepaddle-gpu). Add cudnn/cublas bin to PATH for paddle.
set "NV=C:\Users\Administrator\PycharmProjects\PythonProject\.venv\Lib\site-packages\nvidia"
set "PATH=%NV%\cudnn\bin;%NV%\cublas\bin;%PATH%"
cd /d "E:\flbprj\floorball_backend"
"C:\Users\Administrator\PycharmProjects\PythonProject\.venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8001
