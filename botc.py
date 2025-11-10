# bot.py
import os
import asyncio
import schedule
import time
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv
import threading
from groq import Groq

load_dotenv()

# Configuration
TELEGRAM_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
GROQ_API_KEY = os.getenv('GROQ_API_KEY')
GMAIL_USER = os.getenv('GMAIL_USER')
GMAIL_PASSWORD = os.getenv('GMAIL_APP_PASSWORD')
MANAGER_EMAIL = os.getenv('PLANT_MANAGER_EMAIL')
YOUR_NAME = os.getenv('YOUR_NAME')
YOUR_CHAT_ID = os.getenv('YOUR_TELEGRAM_CHAT_ID')

# User sessions storage
user_sessions = {}

# IT Questions
QUESTIONS = [
    "🖥️ What systems or equipment did you work on today? (servers, PLCs, network, printers, computers)",
    "⚠️ Any system downtime or outages today? How long and what was affected?",
    "🔧 Did you perform any maintenance or updates? (backups, patches, firmware)",
    "🎫 What support tickets or user issues did you resolve today?",
    "🔄 Any recurring problems or complaints from production/office staff?",
    "🏭 Did any IT issues affect production today? (machine connectivity, ERP, network)",
    "📞 Any requests from production managers or operators?",
    "🔒 Any security concerns, suspicious activity, or access issues?",
    "💾 Did you review or update any backups today?",
    "📊 Any ongoing projects or tasks you're working on? (upgrades, installations)",
    "📅 What's planned for tomorrow or any upcoming issues?",
    "🛠️ Do you need any equipment, parts, or external support?"
]

# Keep Groq client persistent for speed ⚡
groq_client = Groq(api_key=GROQ_API_KEY)


class ReportSession:
    def __init__(self):
        self.current_question = 0
        self.answers = []
        self.start_time = datetime.now()
    
    def add_answer(self, question, answer):
        self.answers.append({
            'question': question,
            'answer': answer,
            'timestamp': datetime.now()
        })


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 **IT Daily Report Bot**\n\n"
        "Hi Odezulu! I help you create daily IT reports without typing.\n\n"
        "Commands:\n"
        "/report - Start daily report\n"
        "/cancel - Cancel current report\n\n"
        "I'll ask you questions, you answer with voice or text!",
        parse_mode='Markdown'
    )


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_sessions[chat_id] = ReportSession()

    await update.message.reply_text(
        "📋 **Starting Daily IT Report**\n\n"
        "I'll ask you 12 questions about your day.\n"
        "Reply with voice messages or text.\n"
        "Say 'skip', 'nothing', or 'n/a' if a question doesn't apply.\n\n"
        "Ready? Here we go! 👇",
        parse_mode='Markdown'
    )

    await asyncio.sleep(1)
    await ask_next_question(update, context)


async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if chat_id in user_sessions:
        del user_sessions[chat_id]
        await update.message.reply_text("❌ Report cancelled.")
    else:
        await update.message.reply_text("No active report to cancel.")


async def ask_next_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)

    if not session:
        return
    
    if session.current_question >= len(QUESTIONS):
        await generate_report(update, context)
        return

    question = QUESTIONS[session.current_question]
    qnum = session.current_question + 1

    await context.bot.send_message(
        chat_id=chat_id,
        text=f"**Question {qnum}/{len(QUESTIONS)}:**\n\n{question}",
        parse_mode='Markdown'
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)

    if not session:
        await update.message.reply_text("No active report. Type /report to start!")
        return

    if update.message.voice:
        await update.message.reply_text(
            "🎤 Voice received! Please also send a quick text summary, "
            "or type 'skip' if you want to skip this question."
        )
        return

    answer = update.message.text
    question = QUESTIONS[session.current_question]

    session.add_answer(question, answer)
    session.current_question += 1

    if session.current_question < len(QUESTIONS):
        await asyncio.sleep(0.5)
        await ask_next_question(update, context)
    else:
        await generate_report(update, context)


async def generate_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)

    await context.bot.send_message(
        chat_id=chat_id,
        text="✨ Generating your professional report with Groq...\n⏳ Fastest AI engine loading...",
        parse_mode='Markdown'
    )

    try:
        qa_text = "\n\n".join([
            f"Q{i+1}: {qa['question']}\nA{i+1}: {qa['answer']}"
            for i, qa in enumerate(session.answers)
        ])

        # ⚡ Optimized Groq call
        response = groq_client.chat.completions.create(
            model="llama-3.1-70b-versatile",
            messages=[{
                "role": "user",
                "content": f"""
Write a professional IT daily report for a plastic manufacturing plant.

Q&A responses:
{qa_text}

Create sections ONLY if they have actual content:
- SYSTEMS & MAINTENANCE
- USER SUPPORT
- PRODUCTION IMPACT
- SECURITY & BACKUPS
- ONGOING PROJECTS
- TOMORROW'S PLAN
- ADDITIONAL NOTES

Keep it concise, professional, clear, and actionable.
"""
            }]
        )

        report = response.choices[0].message.content

        send_email(report)

        preview = report[:500] + "..." if len(report) > 500 else report

        await context.bot.send_message(
            chat_id=chat_id,
            text=f"✅ **Report Generated & Sent!**\n📧 Sent to: {MANAGER_EMAIL}\n\n"
                 f"📄 **Preview:**\n\n{preview}",
            parse_mode='Markdown'
        )

        del user_sessions[chat_id]

    except Exception as e:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ Error generating report: {str(e)}\nTry again with /report"
        )
        if chat_id in user_sessions:
            del user_sessions[chat_id]


def send_email(report_body):
    try:
        today = datetime.now().strftime("%A, %B %d, %Y")

        msg = MIMEMultipart('alternative')
        msg['Subject'] = f"IT Daily Report - {today}"
        msg['From'] = GMAIL_USER
        msg['To'] = MANAGER_EMAIL

        text_body = f"{report_body}\n\nBest regards,\n{YOUR_NAME}\nIT Department"

        html_body = f"""
        <html><body><pre style="white-space: pre-wrap;">
{report_body}

Best regards,
{YOUR_NAME}
IT Department
        </pre></body></html>
        """

        msg.attach(MIMEText(text_body, 'plain'))
        msg.attach(MIMEText(html_body, 'html'))

        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.send_message(msg)

        print(f"Email sent to {MANAGER_EMAIL}")

    except Exception as e:
        print(f"Email error: {e}")
        raise


def run_schedule():
    while True:
        schedule.run_pending()
        time.sleep(60)


def main():
    print("🤖 IT Report Bot Starting...")
    print(f"📧 Reports sent to: {MANAGER_EMAIL}")
    print(f"👤 Signed as: {YOUR_NAME}")

    application = Application.builder().token(TELEGRAM_TOKEN).build()

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("report", report_command))
    application.add_handler(CommandHandler("cancel", cancel_command))
    application.add_handler(MessageHandler(filters.TEXT | filters.VOICE, handle_message))

    schedule.every().day.at("16:00").do(
        lambda: print("⏰ 4 PM reminder - send /report to your bot!")
    )

    threading.Thread(target=run_schedule, daemon=True).start()

    print("💬 Bot running! /start or /report")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
