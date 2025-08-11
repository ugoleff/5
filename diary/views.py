from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import LoginView as DjangoLoginView
from django.contrib.auth.views import LogoutView as DjangoLogoutView
from django.db import transaction
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from .forms import TravelForm, TravelImageFormSet, UserCreationForm
from .models import Travel


class SignUpView(CreateView):
    """
    Handles new user registration.

    On successful registration, a success message is displayed, and the user
    is redirected to the login page.
    """

    form_class = UserCreationForm
    success_url = reverse_lazy("login")
    template_name = "registration/signup.html"

    def form_valid(self, form: UserCreationForm) -> render:
        """
        Called if the form is valid. Saves the user and displays a success message.

        Args:
            form: The valid user creation form instance.

        Returns:
            An HttpResponse redirecting to the success_url.
        """
        messages.success(
            self.request, "Регистрация прошла успешно! Теперь вы можете войти."
        )
        return super().form_valid(form)


class LoginView(DjangoLoginView):
    """
    Handles user login.

    If the user is already authenticated, they are redirected.
    On successful login, a success message is displayed, and the user is
    redirected to their travel list.
    """

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def get_success_url(self) -> str:
        """
        Returns the URL to redirect to after successful login.

        Returns:
            The URL for the user's travel list page.
        """
        messages.success(self.request, "Вход выполнен успешно!")
        return reverse_lazy("user_travels")


class LogoutView(LoginRequiredMixin, DjangoLogoutView):
    """
    Handles user logout.

    Requires the user to be logged in. Displays a success message
    and redirects to the main travel list page after logout.
    """

    def get_next_page(self) -> str:
        """
        Returns the URL to redirect to after successful logout.

        Returns:
            The URL for the main travel list page.
        """
        messages.success(self.request, "Вы успешно вышли из системы.")
        return reverse_lazy("travel_list")


class TravelListView(ListView):
    """
    Displays a list of all public travels.

    Travels are paginated for easier browsing.
    """

    model = Travel
    template_name = "diary/travel_list.html"
    context_object_name = "travels"
    paginate_by = 10


class UserTravelListView(LoginRequiredMixin, ListView):
    """
    Displays a list of travels created by the currently logged-in user.

    Requires authentication. Travels are ordered by creation date, newest first,
    and paginated.
    """

    model = Travel
    template_name = "diary/user_travels.html"
    context_object_name = "travels"
    paginate_by = 10

    def get_queryset(self):
        """
        Returns the queryset of travels filtered by the current user.

        Returns:
            A QuerySet of Travel objects belonging to the logged-in user,
            ordered by creation date (descending).
        """
        return Travel.objects.filter(user=self.request.user).order_by(
            "-created_at"
        )


class TravelDetailView(DetailView):
    """
    Displays detailed information for a single travel entry.

    Includes associated images for the travel.
    """

    model = Travel
    template_name = "diary/travel_detail.html"
    context_object_name = "travel"

    def get_context_data(self, **kwargs) -> dict:
        """
        Adds associated images to the context.

        Args:
            **kwargs: Keyword arguments passed to the parent method.

        Returns:
            A dictionary containing context data, including 'images'.
        """
        context = super().get_context_data(**kwargs)
        context["images"] = self.object.images.all()
        return context


class TravelCreateView(LoginRequiredMixin, CreateView):
    """
    Allows authenticated users to create new travel entries.

    Handles the main travel form and a formset for uploading associated images.
    Image uploads are processed atomically with the travel creation.
    """

    model = Travel
    form_class = TravelForm
    template_name = "diary/travel_form.html"

    def get_context_data(self, **kwargs) -> dict:
        """
        Adds the image formset and other UI elements to the context.

        Args:
            **kwargs: Keyword arguments passed to the parent method.

        Returns:
            A dictionary containing context data, including 'image_formset',
            'form_title', and 'button_text'.
        """
        data = super().get_context_data(**kwargs)
        if self.request.POST:
            data["image_formset"] = TravelImageFormSet(
                self.request.POST, self.request.FILES, prefix="images"
            )
        else:
            data["image_formset"] = TravelImageFormSet(prefix="images")
        data["form_title"] = "Добавить новое путешествие"
        data["button_text"] = "Сохранить путешествие"
        return data

    def form_valid(self, form: TravelForm):
        """
        Handles valid form submission for creating a travel entry and its images.

        Saves the travel instance, associating it with the current user.
        Saves the image formset if it's valid. All operations are performed
        within a database transaction.

        Args:
            form: The valid travel form instance.

        Returns:
            An HttpResponse redirecting to the newly created travel's detail page
            on success, or re-renders the form with errors on image_formset invalidity.
        """
        context = self.get_context_data()
        image_formset = context["image_formset"]
        with transaction.atomic():
            form.instance.user = self.request.user
            self.object = form.save()
            if image_formset.is_valid():
                image_formset.instance = self.object
                image_formset.save()
            else:
                return self.form_invalid(form)
        messages.success(self.request, "Путешествие успешно создано!")
        return redirect(self.object.get_absolute_url())


class TravelUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """
    Allows the owner of a travel entry to edit it.

    Includes functionality to update the main travel details and manage
    associated images using a formset. Ensures that only the travel's owner
    can perform updates.
    """

    model = Travel
    form_class = TravelForm
    template_name = "diary/travel_form.html"

    def test_func(self) -> bool:
        """
        Checks if the current user is the owner of the travel entry.

        Returns:
            True if the current user is the owner, False otherwise.
        """
        travel = self.get_object()
        return self.request.user == travel.user

    def handle_no_permission(self) -> HttpResponseForbidden:
        """
        Handles attempts to access the update view without permission.

        Displays an error message and redirects the user.

        Returns:
            An HttpResponse redirecting to the user's travel list if authenticated,
            or to the login page otherwise.
        """
        messages.error(
            self.request, "У вас нет прав для редактирования этой записи."
        )
        if self.request.user.is_authenticated:
            return redirect("user_travels")
        return redirect("login")

    def get_context_data(self, **kwargs) -> dict:
        """
        Adds the image formset and other UI elements to the context for editing.

        Args:
            **kwargs: Keyword arguments passed to the parent method.

        Returns:
            A dictionary containing context data, including 'image_formset',
            'form_title', and 'button_text'.
        """
        data = super().get_context_data(**kwargs)
        if self.request.POST:
            data["image_formset"] = TravelImageFormSet(
                self.request.POST,
                self.request.FILES,
                instance=self.object,
                prefix="images",
            )
        else:
            data["image_formset"] = TravelImageFormSet(
                instance=self.object, prefix="images"
            )
        data["form_title"] = f"Редактировать: {self.object.title}"
        data["button_text"] = "Сохранить изменения"
        return data

    def form_valid(self, form: TravelForm):
        """
        Handles valid form submission for updating a travel entry and its images.

        Saves the updated travel instance and the image formset if valid.
        All operations are performed within a database transaction.

        Args:
            form: The valid travel form instance.

        Returns:
            An HttpResponse redirecting to the updated travel's detail page
            on success, or re-renders the form with errors on image_formset invalidity.
        """
        context = self.get_context_data()
        image_formset = context["image_formset"]
        with transaction.atomic():
            self.object = form.save()
            if image_formset.is_valid():
                image_formset.save()
            else:
                return self.form_invalid(form)
        messages.success(self.request, "Путешествие успешно обновлено!")
        return redirect(self.object.get_absolute_url())

    def get_success_url(self) -> str:
        """
        Returns the URL to redirect to after a successful update.

        Returns:
            The absolute URL of the updated travel object.
        """
        return self.object.get_absolute_url()


class TravelDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    """
    Allows the owner of a travel entry to delete it.

    Ensures that only the travel's owner can perform the deletion.
    Displays a confirmation page before deletion.
    """

    model = Travel
    template_name = "diary/travel_confirm_delete.html"
    success_url = reverse_lazy("user_travels")
    context_object_name = "travel"

    def test_func(self) -> bool:
        """
        Checks if the current user is the owner of the travel entry.

        Returns:
            True if the current user is the owner, False otherwise.
        """
        travel = self.get_object()
        return self.request.user == travel.user

    def handle_no_permission(self) -> HttpResponseForbidden:
        """
        Handles attempts to access the delete view without permission.

        Displays an error message and redirects the user.

        Returns:
            An HttpResponse redirecting to the user's travel list if authenticated,
            or to the login page otherwise.
        """
        messages.error(
            self.request, "У вас нет прав для удаления этой записи."
        )
        if self.request.user.is_authenticated:
            return redirect("user_travels")
        return redirect("login")

    def form_valid(self, form):
        """
        Handles the deletion of the travel entry.

        Displays a success message after successful deletion.

        Args:
            form: The form instance (usually empty for DeleteView).

        Returns:
            An HttpResponse redirecting to the success_url.
        """
        messages.success(
            self.request,
            f"Путешествие '{self.object.title}' было успешно удалено.",
        )
        return super().form_valid(form)