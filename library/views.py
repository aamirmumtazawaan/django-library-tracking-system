from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .models import Author, Book, Loan, Member
from .serializers import (
    AuthorSerializer,
    BookSerializer,
    LoanSerializer,
    MemberSerializer,
)
from .tasks import send_loan_notification


class AuthorViewSet(viewsets.ModelViewSet):
    queryset = Author.objects.all()
    serializer_class = AuthorSerializer

class BookPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.all().select_related("author")
    serializer_class = BookSerializer

    pagination_class = BookPagination
    @action(detail=True, methods=['post'])
    def loan(self, request, pk=None):
        book = self.get_object()
        if book.available_copies < 1:
            return Response({'error': 'No available copies.'}, status=status.HTTP_400_BAD_REQUEST)
        member_id = request.data.get('member_id')
        try:
            member = Member.objects.get(id=member_id)
        except Member.DoesNotExist:
            return Response({'error': 'Member does not exist.'}, status=status.HTTP_400_BAD_REQUEST)
        loan = Loan.objects.create(book=book, member=member)
        book.available_copies -= 1
        book.save()
        send_loan_notification.delay(loan.id)
        return Response({'status': 'Book loaned successfully.'}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def return_book(self, request, pk=None):
        book = self.get_object()
        member_id = request.data.get('member_id')
        try:
            loan = Loan.objects.get(book=book, member__id=member_id, is_returned=False)
        except Loan.DoesNotExist:
            return Response({'error': 'Active loan does not exist.'}, status=status.HTTP_400_BAD_REQUEST)
        loan.is_returned = True
        loan.return_date = timezone.now().date()
        loan.save()
        book.available_copies += 1
        book.save()
        return Response({'status': 'Book returned successfully.'}, status=status.HTTP_200_OK)

class MemberViewSet(viewsets.ModelViewSet):
    queryset = Member.objects.all()
    serializer_class = MemberSerializer
    
    @action(detail=False, methods=['get'])
    def top_active(self,request):
        top_active_members = Member.objects.annotate(
            loan_count = Count("loans",filter=Q(loans__is_returned=False))
        ).filter(loan_count__gt=0).order_by("-loan_count")[:5].select_related("user")

        data = [
            {
                "id": top_member.id,
                "username":top_member.user.username,
                "active_loans":top_member.loan_count,
                "email":top_member.user.email
            }
            for top_member in top_active_members
        ]
        return Response(data=data, status=status.HTTP_200_OK)



class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.all()
    serializer_class = LoanSerializer

    @action(detail=True, methods=['post'])
    def extend_due_date(self, request, pk=None):
        additional_days = request.data.get("additional_days")

        if not additional_days or not isinstance(additional_days,int) or not additional_days > 0:
            return Response({'error': 'Additional Days should be a positive integer greater than 0'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            loan  = self.get_object()
            if loan.due_date < timezone.now().date():
                return Response({'error': 'Loan of this book is already Due and cant be extended.'}, status=status.HTTP_400_BAD_REQUEST)
            
            loan.due_date = loan.due_date + timezone.timedelta(days=additional_days)
            loan.save()
            return Response({'status': 'Loan date successfully extended.'}, status=status.HTTP_200_OK)


        except Exception as e:
            return Response({'error': 'Loan of this book could not be extended.'}, status=status.HTTP_400_BAD_REQUEST)



