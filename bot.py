# bot.py
import os
import asyncio
import schedule
import time
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
# import anthropic
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv
import threading
from groq import Groq
import logging
logging.basicConfig(level=logging.INFO)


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

# IT Questions for plastic manufacturing plant
QUESTIONS = [
    "🖥️ What systems or equipment did you work on today? (servers, PLCs, network, printers, computers)",
    "⚠️ Any system downtime or outages today? How long and what was affected?",
    # "🔧 Did you perform any maintenance or updates? (backups, patches, firmware)",
    # "🎫 What support tickets or user issues did you resolve today?",
    # "🔄 Any recurring problems or complaints from production/office staff?",
    # "🏭 Did any IT issues affect production today? (machine connectivity, ERP, network)",
    # "📞 Any requests from production managers or operators?",
    # "🔒 Any security concerns, suspicious activity, or access issues?",
    # "💾 Did you review or update any backups today?",
    # "📊 Any ongoing projects or tasks you're working on? (upgrades, installations)",
    # "📅 What's planned for tomorrow or any upcoming issues?",
    # "🛠️ Do you need any equipment, parts, or external support?"
]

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

# Command handlers
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the bot"""
    await update.message.reply_text(
        "🤖 **IT Daily Report Bot**\n\n"
        "Hi Odezulu! I help you create daily IT reports without typing.\n\n"
        "Commands:\n"
        "/report - Start daily report\n"
        "/cancel - Cancel current report\n\n"
        "I'll ask you questions, you answer with voice or text!",
    )

async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the daily report"""
    chat_id = update.effective_chat.id
    
    # Initialize session
    user_sessions[chat_id] = ReportSession()
    
    await update.message.reply_text(
        "📋 **Starting Daily IT Report**\n\n"
        "I'll ask you 12 questions about your day.\n"
        "Reply with voice messages or text.\n"
        "Say 'skip', 'nothing', or 'n/a' if a question doesn't apply.\n\n"
        "Ready? Here we go! 👇"
    )
    
    # Wait a moment then ask first question
    await asyncio.sleep(2)
    await ask_next_question(update, context)

async def cancel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancel the current report"""
    chat_id = update.effective_chat.id
    if chat_id in user_sessions:
        del user_sessions[chat_id]
        await update.message.reply_text("❌ Report cancelled.")
    else:
        await update.message.reply_text("No active report to cancel.")

async def ask_next_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ask the next question"""
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)
    
    if not session:
        return
    
    if session.current_question >= len(QUESTIONS):
        await generate_report(update, context)
        return
    
    question = QUESTIONS[session.current_question]
    question_num = session.current_question + 1
    total = len(QUESTIONS)
    
    await context.bot.send_message(
        chat_id=chat_id,
        text=f"**Question {question_num}/{total}:**\n\n{question}",
        parse_mode='Markdown'
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text and voice messages"""
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)
    
    if not session:
        await update.message.reply_text(
            "No active report. Type /report to start!"
        )
        return
    
    # Handle voice message (Groq transcription)
    if update.message.voice:
        try:
            # Download voice file
            file = await update.message.voice.get_file()
            file_path = "voice_message.ogg"
            await file.download_to_drive(file_path)

            # Transcribe with Groq Whisper
            groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))
            with open(file_path, "rb") as audio:
                transcript = groq_client.audio.transcriptions.create(
                    model="whisper-large-v3",
                    file=audio
                )

            answer = transcript.text
            await update.message.reply_text(f"📝 Transcribed: {answer}")

        except Exception as e:
            await update.message.reply_text(
                f"❌ Voice transcription failed: {str(e)}\n"
                "Please type your answer instead."
            )
            return

    # Handle text message
    elif update.message.text:
        answer = update.message.text
    else:
        return
    
    # Store answer
    current_q = QUESTIONS[session.current_question]
    session.add_answer(current_q, answer)
    session.current_question += 1
    
    # Ask next question or finish
    if session.current_question < len(QUESTIONS):
        await asyncio.sleep(1)
        await ask_next_question(update, context)
    else:
        await generate_report(update, context)

# async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text and voice messages"""
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)
    
    if not session:
        await update.message.reply_text(
            "No active report. Type /report to start!"
        )
        return
    
    # Get the answer
    if update.message.voice:
        # Voice message - Telegram doesn't provide transcription in bot API
        # We'll note it was voice and ask user to also type or use external transcription
        answer = "[Voice message received - please also type a brief summary or use /skip]"
        await update.message.reply_text(
            "🎤 Voice received! Please also send a quick text summary, "
            "or type 'skip' if you want to skip this question."
        )
        return
    elif update.message.text:
        answer = update.message.text
    else:
        return
    
    # Store answer
    current_q = QUESTIONS[session.current_question]
    session.add_answer(current_q, answer)
    session.current_question += 1
    
    # Ask next question or finish
    if session.current_question < len(QUESTIONS):
        await asyncio.sleep(1)
        await ask_next_question(update, context)
    else:
        await generate_report(update, context)

async def generate_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Generate report with Groq AI and email it"""
    chat_id = update.effective_chat.id
    session = user_sessions.get(chat_id)
    
    if not session:
        return
    
    await context.bot.send_message(
        chat_id=chat_id,
        text="Generating your professional report with Groq AI...\n⏳ This will take a few seconds."
    )
    
    try:
        # Prepare Q&A text for Groq
        qa_text = "\n\n".join([
            f"Q{i+1}: {qa['question']}\nA{i+1}: {qa['answer']}"
            for i, qa in enumerate(session.answers)
        ])
        
        # Call Groq API


        client =  Groq(api_key=os.getenv('GROQ_API_KEY'))
        
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{
                "role": "user",
                "content": f"""Generate a clean, professional DAILY IT REPORT (no markdown, no hashtags, no symbols, no bold text).

Format the report EXACTLY like this:

Subject: IT Daily Report – {datetime.now().strftime("%B %d, %Y")}

SYSTEMS & MAINTENANCE:
<content>

USER SUPPORT:
<content>

PRODUCTION IMPACT:
<content>

SECURITY & BACKUPS:
<content>

ONGOING PROJECTS:
<content>

TOMORROW'S PLAN:
<content>

ADDITIONAL NOTES:
<content>

Rules:
- Do NOT use markdown (#, ##, **, etc.)
- Do NOT add emojis
- Only include sections that have meaningful content
- If an answer was "nothing", "skip", "n/a", or blank, omit that section entirely
- Write it as a clean email-style plain text report

Here are today's Q&A responses:

{qa_text}
"""

            }]
        )

        report = response.choices[0].message.content
                
        # Send email
        send_email(report)
        
        # Show preview to user
        preview = report[:500] + "..." if len(report) > 500 else report
        
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"✅ **Report Generated and Sent!**\n\n"
                 f"📧 Sent to: {MANAGER_EMAIL}\n\n"
                 f"📄 **Preview:**\n\n{preview}",
        )
        
        # Cleanup session
        del user_sessions[chat_id]
        
    except Exception as e:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ Error generating report: {str(e)}\n\nPlease try again with /report"
        )
        if chat_id in user_sessions:
            del user_sessions[chat_id]

def send_email(report_body):
    """Send email via Gmail"""
    try:
        today = datetime.now().strftime("%A, %B %d, %Y")
        
        msg = MIMEMultipart('alternative')
        msg['Subject'] = f"IT Daily Report - {today}"
        msg['From'] = GMAIL_USER
        msg['To'] = MANAGER_EMAIL
        
        # Plain text version
        text_body = f"{report_body}\n\nBest regards,\n{YOUR_NAME}\nIT Department"
        
        # HTML version
        html_body = f"""
        <html>
        <body style="font-family: Arial, sans-serif;">
        <pre style="white-space: pre-wrap; font-family: Arial, sans-serif;">
{report_body}

Best regards,
{YOUR_NAME}
IT Department
        </pre>
        </body>
        </html>
        """
        
        part1 = MIMEText(text_body, 'plain')
        part2 = MIMEText(html_body, 'html')
        
        msg.attach(part1)
        msg.attach(part2)
        
        # Send email
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USER, GMAIL_PASSWORD)
            server.send_message(msg)
        
        print(f"✅ Email sent successfully to {MANAGER_EMAIL}")
        
    except Exception as e:
        print(f"❌ Email error: {e}")
        raise

# Scheduled daily reminder
def scheduled_reminder():
    """Send daily reminder at 4 PM"""
    if YOUR_CHAT_ID:
        # We need to run this in the bot's event loop
        # This is a simplified version - in production use APScheduler
        print(f"⏰ Sending 4 PM reminder to chat {YOUR_CHAT_ID}")
        # Note: This needs to be implemented with the running bot instance
        # See the run_schedule function below

def run_schedule():
    """Run schedule in background thread"""
    while True:
        schedule.run_pending()
        time.sleep(60)

# Main function
def main():
    """Start the bot"""
    print("🤖 IT Report Bot Starting...")
    print(f"📧 Reports will be sent to: {MANAGER_EMAIL}")
    print(f"👤 Signed as: {YOUR_NAME}")
    
    # Create application
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("report", report_command))
    application.add_handler(CommandHandler("cancel", cancel_command))
    application.add_handler(MessageHandler(
        filters.TEXT | filters.VOICE, 
        handle_message
    ))
    
    # Schedule daily reminder at 4 PM Lagos time
    schedule.every().day.at("16:00").do(
        lambda: print("⏰ 4 PM reminder - send /report to your bot!")
    )
    
    # Start schedule in background
    schedule_thread = threading.Thread(target=run_schedule, daemon=True)
    schedule_thread.start()
    
    print("✅ Bot is running!")
    print("💬 Message your bot with /start or /report")
    print("⏰ Daily reminder scheduled for 4:00 PM")
    
    # Start polling
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()