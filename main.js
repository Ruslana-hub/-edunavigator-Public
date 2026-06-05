// ============================================
// 1. Mobile menu toggle
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    const mobileMenuButton = document.getElementById('mobile-menu-button');
    const mobileMenu = document.getElementById('mobile-menu');

    if (mobileMenuButton && mobileMenu) {
        mobileMenuButton.addEventListener('click', function () {
            const isHidden = mobileMenu.classList.contains('hidden');
            if (isHidden) {
                mobileMenu.classList.remove('hidden');
                mobileMenu.style.maxHeight = '0px';
                mobileMenu.style.overflow = 'hidden';
                mobileMenu.style.transition = 'max-height 0.3s ease-in-out';
                requestAnimationFrame(function () {
                    mobileMenu.style.maxHeight = mobileMenu.scrollHeight + 'px';
                });
                setTimeout(function () {
                    mobileMenu.style.maxHeight = '';
                    mobileMenu.style.overflow = '';
                }, 300);
            } else {
                mobileMenu.style.maxHeight = mobileMenu.scrollHeight + 'px';
                mobileMenu.style.overflow = 'hidden';
                mobileMenu.style.transition = 'max-height 0.3s ease-in-out';
                requestAnimationFrame(function () {
                    mobileMenu.style.maxHeight = '0px';
                });
                setTimeout(function () {
                    mobileMenu.classList.add('hidden');
                    mobileMenu.style.maxHeight = '';
                    mobileMenu.style.overflow = '';
                }, 300);
            }
        });
    }
});

// ============================================
// 2. Favorites toggle
// ============================================
async function toggleFavorite(institutionId, button) {
    try {
        const response = await fetch('/api/favorites/toggle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ institution_id: institutionId })
        });

        if (!response.ok) {
            if (response.status === 401) {
                window.location.href = '/login';
                return;
            }
            throw new Error('Ошибка сервера');
        }

        const data = await response.json();

        if (data.status === 'added') {
            button.classList.add('text-red-500');
            button.classList.remove('text-gray-400');
            button.innerHTML = '<svg class="w-5 h-5 inline mr-1" fill="currentColor" viewBox="0 0 20 20"><path fill-rule="evenodd" d="M3.172 5.172a4 4 0 015.656 0L10 6.343l1.172-1.171a4 4 0 115.656 5.656L10 17.657l-6.828-6.829a4 4 0 010-5.656z" clip-rule="evenodd"/></svg> В избранном';
        } else {
            button.classList.remove('text-red-500');
            button.classList.add('text-gray-400');
            button.innerHTML = '<svg class="w-5 h-5 inline mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z"/></svg> В избранное';
        }

        // If on favorites page, remove the card with animation
        if (window.location.pathname === '/favorites') {
            const card = button.closest('.favorite-card');
            if (card) {
                card.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
                card.style.opacity = '0';
                card.style.transform = 'scale(0.95)';
                setTimeout(function () {
                    card.remove();
                    // Check if there are no more favorites
                    const remaining = document.querySelectorAll('.favorite-card');
                    if (remaining.length === 0) {
                        const container = document.getElementById('favorites-container');
                        if (container) {
                            container.innerHTML = '<div class="text-center py-12"><p class="text-gray-500 text-lg">У вас пока нет избранных заведений</p><a href="/institutions" class="mt-4 inline-block px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition">Перейти к каталогу</a></div>';
                        }
                    }
                }, 300);
            }
        }
    } catch (error) {
        console.error('Ошибка при обновлении избранного:', error);
    }
}

// ============================================
// 3. Compare dropdown handler
// ============================================
function goToCompare() {
    const select1 = document.getElementById('compare-select-1');
    const select2 = document.getElementById('compare-select-2');
    const id1 = select1 ? select1.value : '';
    const id2 = select2 ? select2.value : '';

    if (!id1 || !id2) {
        const errorEl = document.getElementById('compare-error');
        if (errorEl) {
            errorEl.textContent = 'Пожалуйста, выберите оба заведения для сравнения';
            errorEl.classList.remove('hidden');
            setTimeout(function () {
                errorEl.classList.add('hidden');
            }, 3000);
        }
        return;
    }

    if (id1 === id2) {
        const errorEl = document.getElementById('compare-error');
        if (errorEl) {
            errorEl.textContent = 'Выберите разные заведения для сравнения';
            errorEl.classList.remove('hidden');
            setTimeout(function () {
                errorEl.classList.add('hidden');
            }, 3000);
        }
        return;
    }

    window.location.href = '/compare?id1=' + encodeURIComponent(id1) + '&id2=' + encodeURIComponent(id2);
}

// ============================================
// 4. Star rating selector for review form
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    const starsContainer = document.getElementById('star-rating');
    const ratingInput = document.getElementById('rating-input');

    if (starsContainer && ratingInput) {
        const stars = starsContainer.querySelectorAll('.star');

        function updateStars(rating) {
            stars.forEach(function (star, index) {
                if (index < rating) {
                    star.classList.add('text-yellow-400');
                    star.classList.remove('text-gray-300');
                    star.querySelector('svg').setAttribute('fill', 'currentColor');
                } else {
                    star.classList.remove('text-yellow-400');
                    star.classList.add('text-gray-300');
                    star.querySelector('svg').setAttribute('fill', 'currentColor');
                }
            });
        }

        stars.forEach(function (star, index) {
            star.addEventListener('click', function () {
                const rating = index + 1;
                ratingInput.value = rating;
                updateStars(rating);
            });

            star.addEventListener('mouseenter', function () {
                updateStars(index + 1);
            });
        });

        starsContainer.addEventListener('mouseleave', function () {
            const currentRating = parseInt(ratingInput.value) || 0;
            updateStars(currentRating);
        });

        // Initialize with existing value
        const initialRating = parseInt(ratingInput.value) || 0;
        if (initialRating > 0) {
            updateStars(initialRating);
        }
    }
});

// ============================================
// 5. Confirm delete dialogs
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.delete-form').forEach(function (form) {
        form.addEventListener('submit', function (e) {
            if (!confirm('Вы уверены, что хотите удалить?')) {
                e.preventDefault();
            }
        });
    });
});

// ============================================
// 6. Flash message auto-dismiss after 5 seconds
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    const flashMessages = document.querySelectorAll('.flash-message');

    flashMessages.forEach(function (message) {
        // Add close button handler
        const closeBtn = message.querySelector('.flash-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', function () {
                dismissFlash(message);
            });
        }

        // Auto-dismiss after 5 seconds
        setTimeout(function () {
            dismissFlash(message);
        }, 5000);
    });

    function dismissFlash(element) {
        element.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
        element.style.opacity = '0';
        element.style.transform = 'translateY(-10px)';
        setTimeout(function () {
            element.remove();
        }, 400);
    }
});

// ============================================
// 7. Filter sidebar toggle on mobile
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    const filterToggle = document.getElementById('filter-toggle');
    const filterSidebar = document.getElementById('filter-sidebar');
    const filterOverlay = document.getElementById('filter-overlay');

    if (filterToggle && filterSidebar) {
        filterToggle.addEventListener('click', function () {
            filterSidebar.classList.toggle('hidden');
            filterSidebar.classList.toggle('fixed');
            filterSidebar.classList.toggle('inset-0');
            filterSidebar.classList.toggle('z-50');
            filterSidebar.classList.toggle('bg-white');
            filterSidebar.classList.toggle('overflow-y-auto');

            if (filterOverlay) {
                filterOverlay.classList.toggle('hidden');
            }

            document.body.classList.toggle('overflow-hidden');
        });

        if (filterOverlay) {
            filterOverlay.addEventListener('click', function () {
                filterSidebar.classList.add('hidden');
                filterSidebar.classList.remove('fixed', 'inset-0', 'z-50', 'bg-white', 'overflow-y-auto');
                filterOverlay.classList.add('hidden');
                document.body.classList.remove('overflow-hidden');
            });
        }
    }

    // Close filter sidebar button
    const filterClose = document.getElementById('filter-close');
    if (filterClose && filterSidebar) {
        filterClose.addEventListener('click', function () {
            filterSidebar.classList.add('hidden');
            filterSidebar.classList.remove('fixed', 'inset-0', 'z-50', 'bg-white', 'overflow-y-auto');
            if (filterOverlay) {
                filterOverlay.classList.add('hidden');
            }
            document.body.classList.remove('overflow-hidden');
        });
    }
});

// ============================================
// 8. Smooth scroll
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('a[href^="#"]').forEach(function (anchor) {
        anchor.addEventListener('click', function (e) {
            var targetId = this.getAttribute('href');
            if (targetId === '#' || targetId === '') return;

            var target = document.querySelector(targetId);
            if (target) {
                e.preventDefault();
                var headerOffset = 80;
                var elementPosition = target.getBoundingClientRect().top;
                var offsetPosition = elementPosition + window.pageYOffset - headerOffset;

                window.scrollTo({
                    top: offsetPosition,
                    behavior: 'smooth'
                });
            }
        });
    });
});

// ============================================
// 9. Profession card expand/collapse
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    document.querySelectorAll('.profession-card-toggle').forEach(function (button) {
        button.addEventListener('click', function () {
            var card = this.closest('.profession-card');
            if (!card) return;

            var content = card.querySelector('.profession-card-content');
            var icon = this.querySelector('.profession-toggle-icon');

            if (!content) return;

            if (content.classList.contains('hidden')) {
                content.classList.remove('hidden');
                content.style.maxHeight = '0px';
                content.style.overflow = 'hidden';
                content.style.transition = 'max-height 0.3s ease-in-out';
                requestAnimationFrame(function () {
                    content.style.maxHeight = content.scrollHeight + 'px';
                });
                setTimeout(function () {
                    content.style.maxHeight = '';
                    content.style.overflow = '';
                }, 300);
                if (icon) {
                    icon.style.transition = 'transform 0.3s ease';
                    icon.style.transform = 'rotate(180deg)';
                }
            } else {
                content.style.maxHeight = content.scrollHeight + 'px';
                content.style.overflow = 'hidden';
                content.style.transition = 'max-height 0.3s ease-in-out';
                requestAnimationFrame(function () {
                    content.style.maxHeight = '0px';
                });
                setTimeout(function () {
                    content.classList.add('hidden');
                    content.style.maxHeight = '';
                    content.style.overflow = '';
                }, 300);
                if (icon) {
                    icon.style.transition = 'transform 0.3s ease';
                    icon.style.transform = 'rotate(0deg)';
                }
            }
        });
    });
});
