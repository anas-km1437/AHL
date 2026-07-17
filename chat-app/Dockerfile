FROM python:3.9-slim

# إعداد مجلد العمل
WORKDIR /app

# نسخ ملف المتطلبات وتثبيت المكتبات
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# نسخ باقي ملفات المشروع
COPY . .

# إنشاء مجلد رفع الملفات المؤقت
RUN mkdir -p static/uploads

# فتح البورت الذي تستخدمه Hugging Face
EXPOSE 7860

# أمر التشغيل
CMD ["python", "app.py"]