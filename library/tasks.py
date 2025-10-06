from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import Loan


@shared_task
def send_loan_notification(loan_id):
    try:
        loan = Loan.objects.get(id=loan_id)
        member_email = loan.member.user.email
        book_title = loan.book.title
        send_mail(
            subject='Book Loaned Successfully',
            message=f'Hello {loan.member.user.username},\n\nYou have successfully loaned "{book_title}".\nPlease return it by the due date.',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member_email],
            fail_silently=False,
        )
    except Loan.DoesNotExist:
        pass


@shared_task
def check_overdue_loans():
    over_due_loans = Loan.objects.filter(is_returned=False,due_date__lt=timezone.now().date()).select_related().select_related("member__user","book").all()
    for over_due in over_due_loans:
        send_mail(
            subject='Book Loan Is Overdue',
            message=f'Hello {over_due.member.user.username},\n\nYou have successfully loaned "{over_due.book.title}".\nPlease return it ASAP.thanks',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[over_due.member.user.email],
            fail_silently=False,
        )

    if over_due_loans:
        print(f"Overdue loans emails sent for {len(over_due_loans)} books.")
