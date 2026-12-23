from django.urls import path

from .api_views import (
    MaterialListAPIView,
    PrintOrderCreateAPIView,
    QuoteCalculateAPIView,
)

urlpatterns = [
    path("materials/", MaterialListAPIView.as_view(), name="material-list"),
    path("quotes/calculate/", QuoteCalculateAPIView.as_view(), name="quote-calculate"),
    path("orders/", PrintOrderCreateAPIView.as_view(), name="order-create"),
]
