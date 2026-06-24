@echo off
cd C:\Users\Thin\depo_yonetim
start python app.py
timeout /t 2
start http://127.0.0.1:5000/giris